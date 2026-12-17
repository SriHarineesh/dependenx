from fastapi import FastAPI

from shared.db import query_one
from shared.events import subscribe

from .clients import fetch_payment

app = FastAPI(title="Notification Service")

OUTBOX: list[dict] = []


@subscribe("payment.completed")
async def on_payment_completed(event: dict):
    payment = await fetch_payment(event["payment_id"])
    contact = query_one("SELECT email, phone_number FROM customers WHERE id = %s", event["user_id"])
    if payment["payment_status"] == "success":
        text = f"Payment received for order #{event['order_id']}: {event['amount']:.2f}"
    else:
        text = f"Payment for order #{event['order_id']} did not go through."
    OUTBOX.append({"email": contact["email"], "sms": contact["phone_number"], "body": text})


@app.get("/notifications/outbox")
def outbox():
    return {"messages": OUTBOX}
