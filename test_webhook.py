
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings

client = TestClient(app)

response = client.get(
    "/api/v1/webhooks/instagram",
    params={
        "hub.mode": "subscribe",
        "hub.verify_token": settings.META_VERIFY_TOKEN,
        "hub.challenge": "123456"
    }
)

print("HTTP STATUS:", response.status_code)
print("RESPONSE:", response.text)
