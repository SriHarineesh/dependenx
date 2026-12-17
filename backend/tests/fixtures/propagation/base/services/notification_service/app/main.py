import httpx
from fastapi import FastAPI

from shared.events import subscribe

from .config import USER_SERVICE_URL

app = FastAPI(title="Notification Service")

OUTBOX: list[dict] = []


@app.post("/notifications/welcome/{user_id}", status_code=202)
async def send_welcome(user_id: int):
    async with httpx.AsyncClient() as client:
        resp = await client.get(f"{USER_SERVICE_URL}/users/{user_id}")
        profile = resp.json()
    message = {"to": profile["email"], "body": f"Welcome to ShopLite, {profile['name']}!"}
    OUTBOX.append(message)
    return {"queued": True, "to": message["to"]}


@subscribe("payment.completed")
def on_payment_completed(event: dict):
    OUTBOX.append(
        {
            "topic": "receipt",
            "body": f"Payment received for order #{event['order_id']}: {event['amount']:.2f}",
        }
    )
