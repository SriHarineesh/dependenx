from fastapi import FastAPI, HTTPException

from .clients import fetch_user, reserve_stock

app = FastAPI(title="Order Service")

PRICES = {"MUG-01": 12.5, "TEE-02": 18.0}
ORDERS: dict[int, dict] = {}


@app.post("/orders", status_code=201)
async def create_order(body: dict):
    user = await fetch_user(body["user_id"])
    reservation = await reserve_stock(body["sku"], body["quantity"])
    if not reservation["reserved"]:
        raise HTTPException(status_code=409, detail="Out of stock")

    order_id = len(ORDERS) + 1
    order = {
        "order_id": order_id,
        "user_id": user["user_id"],
        "customer_name": user["name"],
        "total": PRICES[body["sku"]] * body["quantity"],
        "status": "created",
    }
    ORDERS[order_id] = order
    return order


@app.get("/orders/{order_id}")
def get_order(order_id: int):
    order = ORDERS.get(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order
