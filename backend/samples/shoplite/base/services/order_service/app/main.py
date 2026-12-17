from fastapi import FastAPI, HTTPException

from .clients import charge, fetch_user
from .repository import shipping_address

app = FastAPI(title="Order Service")

PRICES = {"MUG-01": 12.5, "TEE-02": 18.0}
ORDERS: dict[int, dict] = {}


@app.post("/orders", status_code=201)
async def create_order(body: dict):
    user = await fetch_user(body["user_id"])
    order_id = len(ORDERS) + 1
    total = PRICES[body["sku"]] * body["quantity"]
    payment = await charge(order_id, user["user_id"], total)
    order = {
        "order_id": order_id,
        "user_id": user["user_id"],
        "customer_name": user["name"],
        "ship_to": shipping_address(user["user_id"]),
        "total": total,
        "payment_id": payment["payment_id"],
        "status": "placed",
    }
    ORDERS[order_id] = order
    return order


@app.get("/orders/{order_id}")
def get_order(order_id: int):
    order = ORDERS.get(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order
