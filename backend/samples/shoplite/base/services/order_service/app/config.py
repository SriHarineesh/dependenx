import os

USER_SERVICE_URL = os.getenv("USER_SERVICE_URL", "http://user-service:8000")
PAYMENT_SERVICE_URL = os.getenv("PAYMENT_SERVICE_URL", "http://payment-service:8000")
