from fastapi import FastAPI, HTTPException

from shared.events import publish_event

from .gateway import process_payment

app = FastAPI(title="Payment Service")

PAYMENTS: dict[int, dict] = {}


@app.post("/payments", status_code=201)
def create_payment(body: dict):
    result = process_payment(body["amount"])
    payment_id = len(PAYMENTS) + 1
    payment = {
        "payment_id": payment_id,
        "order_id": body["order_id"],
        "amount": body["amount"],
        "payment_status": result["payment_status"],
        "transaction_description": body.get("description", ""),
    }
    PAYMENTS[payment_id] = payment
    publish_event(
        "payment.completed",
        {"payment_id": payment_id, "order_id": body["order_id"], "user_id": body["user_id"], "amount": body["amount"]},
    )
    return payment


@app.get("/payments/{payment_id}")
def get_payment(payment_id: int):
    payment = PAYMENTS.get(payment_id)
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    return payment
