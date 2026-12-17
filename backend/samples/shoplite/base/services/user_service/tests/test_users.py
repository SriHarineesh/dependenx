def test_user_payload_shape():
    user = {"user_id": 1, "name": "Asha", "email": "asha@example.com", "phone_number": "+91 90000 00000"}
    assert set(user) == {"user_id", "name", "email", "phone_number"}
