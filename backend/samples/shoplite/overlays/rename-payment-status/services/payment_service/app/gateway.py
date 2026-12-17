"""Card gateway adapter."""


def process_payment(amount: float, currency: str = "INR") -> dict:
    """Charge the card on file. The gateway is stubbed in this sample."""
    return {"status": "success" if amount > 0 else "failed", "currency": currency}
