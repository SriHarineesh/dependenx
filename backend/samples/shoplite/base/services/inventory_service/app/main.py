from fastapi import FastAPI

app = FastAPI(title="Inventory Service")

STOCK = {"MUG-01": 25, "TEE-02": 4}


@app.post("/inventory/reserve")
def reserve_stock(body: dict):
    available = STOCK.get(body["sku"], 0)
    ok = available >= body["quantity"]
    if ok:
        STOCK[body["sku"]] = available - body["quantity"]
    return {"sku": body["sku"], "reserved": ok, "remaining": STOCK.get(body["sku"], 0)}
