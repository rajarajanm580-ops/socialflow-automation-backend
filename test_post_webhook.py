
import json
import hashlib
import hmac
import pytest

from unittest.mock import AsyncMock, Mock
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.api.v1.endpoints import webhooks


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def create_payload():
    event = {
        "object": "instagram",
        "entry": [
            {
                "id": "17841454016957707",
                "time": 1795092000,
                "changes": [
                    {
                        "field": "comments",
                        "value": {
                            "text": "I am interested in price details",
                            "id": "duplicate-test-001"
                        }
                    }
                ]
            }
        ]
    }

    return json.dumps(event).encode("utf-8")


def create_headers(payload):
    signature_hash = hmac.new(
        settings.META_APP_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256
    ).hexdigest()

    return {
        "X-Hub-Signature-256": f"sha256={signature_hash}",
        "Content-Type": "application/json"
    }


def mock_comment_processing():
    return {
        "results": [
            {
                "comment_id": "duplicate-test-001",
                "commenter_id": "test-user-001",
                "comment_text": "I am interested in price details",
                "matched": True
            }
        ]
    }


def test_valid_comment_and_duplicate(client, monkeypatch):

    processed_ids = set()

    # Isolate comment processing
    monkeypatch.setattr(
        webhooks.comment_processor,
        "process_event",
        lambda data, keyword: mock_comment_processing()
    )

    # Isolate duplicate detection from the real event store
    monkeypatch.setattr(
        webhooks.event_store,
        "is_processed",
        lambda comment_id: comment_id in processed_ids
    )

    monkeypatch.setattr(
        webhooks.event_store,
        "mark_processed",
        lambda comment_id: processed_ids.add(comment_id)
    )

    # Mock AI generation
    monkeypatch.setattr(
        webhooks.ai_reply_service,
        "generate_comment_reply",
        lambda comment_text: "Thanks for your interest!"
    )

    monkeypatch.setattr(
        webhooks.ai_reply_service,
        "generate_reply",
        lambda comment_text, history, commenter_id:
            "Please share your requirements."
    )

    # Mock conversation memory
    monkeypatch.setattr(
        webhooks.conversation_memory,
        "get_history",
        lambda commenter_id: []
    )

    monkeypatch.setattr(
        webhooks.conversation_memory,
        "add_message",
        Mock()
    )

    # Public replies remain disabled during this test
    monkeypatch.setattr(
        settings,
        "PUBLIC_COMMENT_REPLY_ENABLED",
        False
    )

    # Exercise the private-reply path without contacting Instagram
    monkeypatch.setattr(
        settings,
        "PRIVATE_REPLY_ENABLED",
        True
    )

    private_sender = AsyncMock(return_value={"success": True})

    monkeypatch.setattr(
        webhooks.private_reply_service,
        "send_private_reply",
        private_sender
    )

    public_sender = AsyncMock(return_value={"success": True})

    monkeypatch.setattr(
        webhooks.instagram_service,
        "send_public_comment_reply",
        public_sender
    )

    payload = create_payload()
    headers = create_headers(payload)

    # First comment
    first_response = client.post(
        "/api/v1/webhooks/instagram",
        content=payload,
        headers=headers
    )

    print("\n--- FIRST COMMENT TEST ---")
    print("HTTP STATUS:", first_response.status_code)
    print("RESPONSE:", first_response.text)

    assert first_response.status_code == 200

    first_result = first_response.json()["processing"]["results"][0]

    assert first_result["reply_status"] == "ai_responses_generated"
    assert first_result["public_reply_status"] == (
        "generated_test_mode_not_sent"
    )
    assert first_result["private_reply_status"] == "sent"

    # The mocked private sender must be called exactly once
    private_sender.assert_awaited_once()

    # Public sender must never be called
    public_sender.assert_not_awaited()

    # Same comment submitted again
    duplicate_response = client.post(
        "/api/v1/webhooks/instagram",
        content=payload,
        headers=headers
    )

    print("\n--- DUPLICATE COMMENT TEST ---")
    print("HTTP STATUS:", duplicate_response.status_code)
    print("RESPONSE:", duplicate_response.text)

    assert duplicate_response.status_code == 200

    duplicate_result = (
        duplicate_response.json()["processing"]["results"][0]
    )

    assert duplicate_result["reply_status"] == "duplicate_ignored"

    # No second private message should be attempted
    private_sender.assert_awaited_once()

    print("\nVALID COMMENT AND DUPLICATE TESTS PASSED")


def test_invalid_signature(client):

    payload = create_payload()

    invalid_headers = {
        "X-Hub-Signature-256": "sha256=invalid",
        "Content-Type": "application/json"
    }

    response = client.post(
        "/api/v1/webhooks/instagram",
        content=payload,
        headers=invalid_headers
    )

    print("\n--- INVALID SIGNATURE TEST ---")
    print("HTTP STATUS:", response.status_code)
    print("RESPONSE:", response.text)

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid webhook signature"

    print("\nINVALID SIGNATURE TEST PASSED")
