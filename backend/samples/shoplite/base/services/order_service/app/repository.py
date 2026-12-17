from shared.db import query_one


def shipping_address(user_id: int) -> str:
    # Legacy shortcut: reads the User Service table directly.
    row = query_one("SELECT * FROM customers WHERE id = %s", user_id)
    return row["shipping_address"] if row else ""
