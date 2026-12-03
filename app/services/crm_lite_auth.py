
import hashlib
import hmac
import time

from app.core.config import settings


class CRMLiteAuthService:
    """
    Verifies signed requests from the CRM Lite backend.

    Signature format:
        HMAC-SHA256(secret, tenant_id:timestamp)
    """

    MAX_CLOCK_DIFFERENCE_SECONDS = 300

    def verify_request(
        self,
        tenant_id: str,
        timestamp: str,
        signature: str,
    ) -> bool:
        secret = settings.CRM_LITE_SERVICE_SECRET

        if not secret or not tenant_id or not timestamp or not signature:
            return False

        try:
            request_time = int(timestamp)
        except (TypeError, ValueError):
            return False

        if abs(int(time.time()) - request_time) > self.MAX_CLOCK_DIFFERENCE_SECONDS:
            return False

        message = f"{tenant_id}:{timestamp}".encode("utf-8")

        expected_signature = hmac.new(
            secret.encode("utf-8"),
            message,
            hashlib.sha256,
        ).hexdigest()

        return hmac.compare_digest(expected_signature, signature)


crm_lite_auth_service = CRMLiteAuthService()
