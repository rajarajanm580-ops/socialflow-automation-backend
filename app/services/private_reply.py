
import httpx

from app.core.config import settings


class PrivateReplyService:
    """Send a private Instagram reply to a comment."""

    def __init__(self):
        self.base_url = (
            f"https://graph.facebook.com/"
            f"{settings.META_GRAPH_API_VERSION}"
        )

    def check_configuration(self):
        if not settings.INSTAGRAM_ACCESS_TOKEN:
            raise RuntimeError(
                "Instagram access token is not configured."
            )

        if not settings.INSTAGRAM_ACCOUNT_ID:
            raise RuntimeError(
                "Instagram account ID is not configured."
            )

        if not settings.META_GRAPH_API_VERSION:
            raise RuntimeError(
                "Meta Graph API version is not configured."
            )

    async def send_private_reply(
        self,
        comment_id: str,
        message: str
    ) -> dict:

        self.check_configuration()

        if not comment_id or not comment_id.strip():
            raise ValueError("Comment ID is required.")

        if not message or not message.strip():
            raise ValueError("Reply message cannot be empty.")

        url = (
            f"{self.base_url}/"
            f"{settings.INSTAGRAM_ACCOUNT_ID}/messages"
        )

        headers = {
            "Authorization": (
                f"Bearer {settings.INSTAGRAM_ACCESS_TOKEN}"
            ),
            "Content-Type": "application/json"
        }

        payload = {
            "recipient": {
                "comment_id": comment_id.strip()
            },
            "message": {
                "text": message.strip()
            }
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                url,
                headers=headers,
                json=payload
            )

        try:
            response_data = response.json()
        except ValueError:
            response_data = {}

        if not response.is_success:
            error_data = response_data.get("error", {})
            error_message = (
                error_data.get("message")
                if isinstance(error_data, dict)
                else None
            )

            raise RuntimeError(
                f"Instagram API error "
                f"(HTTP {response.status_code}): "
                f"{error_message or 'Request failed'}"
            )

        return response_data


private_reply_service = PrivateReplyService()
