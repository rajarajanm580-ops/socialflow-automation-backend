import hashlib
import hmac

from app.core.config import settings


def verify_meta_signature(
    payload: bytes,
    signature: str | None
) -> bool:

    if not signature or not settings.META_APP_SECRET:
        return False

    expected_signature = "sha256=" + hmac.new(
        settings.META_APP_SECRET.encode("utf-8"),
        payload,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(
        expected_signature,
        signature
    )