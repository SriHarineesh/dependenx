from fastapi import FastAPI, HTTPException

from shared.db import execute, query_one

app = FastAPI(title="User Service")


@app.get("/users/{user_id}")
def get_user(user_id: int):
    row = query_one("SELECT id, name, email, phone_number FROM customers WHERE id = %s", user_id)
    if row is None:
        raise HTTPException(status_code=404, detail="User not found")
    return {"user_id": row["id"], "name": row["name"], "email": row["email"], "phone_number": row["phone_number"]}


@app.post("/users", status_code=201)
def create_user(body: dict):
    execute(
        "INSERT INTO customers (name, email, phone_number) VALUES (%s, %s, %s)",
        body["name"], body["email"], body.get("phone_number"),
    )
    return {"created": True}
