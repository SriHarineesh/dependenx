"""Card gateway adapter."""


def process_payment(amount: float) -> dict:
    """Charge the card on file. The gateway is stubbed in this sample."""
    return {"payment_status": "success" if amount > 0 else "failed"}
