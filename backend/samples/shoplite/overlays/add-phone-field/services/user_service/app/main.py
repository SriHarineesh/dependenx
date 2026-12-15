from fastapi import FastAPI, HTTPException

app = FastAPI(title="User Service")

USERS = {
    101: {"name": "John", "email": "john@example.com", "phone": "+91-90000-00101"},
    102: {"name": "Asha", "email": "asha@example.com"},
}


@app.get("/users/{user_id}")
def get_user(user_id: int):
    record = USERS.get(user_id)
    if record is None:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "user_id": user_id,
        "name": record["name"],
        "email": record["email"],
        "phone": record.get("phone"),
    }


@app.post("/users", status_code=201)
def create_user(body: dict):
    new_id = max(USERS) + 1
    USERS[new_id] = {"name": body["name"], "email": body["email"]}
    return {"user_id": new_id, "name": body["name"], "email": body["email"]}
