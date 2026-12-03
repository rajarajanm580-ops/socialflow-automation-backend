
import hashlib
import hmac
import json
import requests

from app.core.config import settings


# Safe test customer — not a real Instagram user
TEST_CUSTOMER_ID = "TEST_TECHNOLOGY_001"

payload_data = {
    "object": "instagram",
    "entry": [
        {
            "id": settings.INSTAGRAM_ACCOUNT_ID,
            "time": 1795500000,
            "messaging": [
                {
                    "sender": {
                        "id": TEST_CUSTOMER_ID
                    },
                    "recipient": {
                        "id": settings.INSTAGRAM_ACCOUNT_ID
                    },
                    "timestamp": 1795500000,
                    "postback": {
                        "title": "Technology",
                        "payload": "SELECT_TECHNOLOGY"
                    }
                }
            ]
        }
    ]
}

# Generate exact request bytes
payload = json.dumps(
    payload_data,
    separators=(",", ":")
).encode("utf-8")

# Generate Meta-compatible HMAC-SHA256 signature
signature = "sha256=" + hmac.new(
    settings.META_APP_SECRET.encode("utf-8"),
    payload,
    hashlib.sha256
).hexdigest()

headers = {
    "Content-Type": "application/json",
    "X-Hub-Signature-256": signature
}

url = "http://127.0.0.1:8000/api/v1/webhooks/instagram"

print("Sending signed test postback...")

response = requests.post(
    url,
    data=payload,
    headers=headers,
    timeout=30
)

print("HTTP STATUS:", response.status_code)
print("WEBHOOK RESPONSE:")
print(json.dumps(response.json(), indent=4))


