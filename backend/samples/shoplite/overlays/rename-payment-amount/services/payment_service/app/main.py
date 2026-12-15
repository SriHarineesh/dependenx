from fastapi import FastAPI

from shared.events import publish_event

from .clients import fetch_order

app = FastAPI(title="Payment Service")

PAYMENTS: list[dict] = []


@app.post("/payments", status_code=201)
async def create_payment(body: dict):
    order = await fetch_order(body["order_id"])
    payment = {
        "payment_id": len(PAYMENTS) + 1,
        "order_id": order["order_id"],
        "amount": order["total"],
        "charged_user": order["user_id"],
    }
    PAYMENTS.append(payment)
    publish_event(
        "payment.completed",
        {
            "payment_id": payment["payment_id"],
            "order_id": order["order_id"],
            "amount_paid": order["total"],
            "user_id": order["user_id"],
        },
    )
    return payment
