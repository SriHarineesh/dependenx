from app.gateway import process_payment


def test_positive_amount_succeeds():
    assert process_payment(10.0)["payment_status"] == "success"
