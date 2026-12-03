
import httpx

from app.core.config import settings


class InstagramService:

    def __init__(self):
        self.access_token = settings.INSTAGRAM_ACCESS_TOKEN
        self.base_url = (
            f"https://graph.facebook.com/"
            f"{settings.META_GRAPH_API_VERSION}"
        )

    # --------------------------------------------------
    # 1. CREDENTIAL RESOLUTION
    # --------------------------------------------------

    def _resolve_credentials(
        self,
        access_token: str | None = None,
        instagram_account_id: str | None = None,
    ):
        token = access_token or self.access_token
        account_id = (
            instagram_account_id or settings.INSTAGRAM_ACCOUNT_ID
        )

        if not token:
            raise RuntimeError(
                "Instagram access token is not configured."
            )

        if not settings.META_GRAPH_API_VERSION:
            raise RuntimeError(
                "Meta Graph API version is not configured."
            )

        return token, account_id

    def check_configuration(
        self,
        access_token: str | None = None,
        instagram_account_id: str | None = None,
    ):
        self._resolve_credentials(
            access_token,
            instagram_account_id,
        )
        return True

    # --------------------------------------------------
    # 2. COMMON MESSAGE ENDPOINT
    # --------------------------------------------------

    def _messages_url(
        self,
        instagram_account_id: str | None = None,
    ):
        account_id = (
            instagram_account_id or settings.INSTAGRAM_ACCOUNT_ID
        )

        if not account_id:
            raise RuntimeError(
                "Instagram account ID is not configured."
            )

        return f"{self.base_url}/{account_id}/messages"

    async def _send_message_payload(
        self,
        recipient_id: str,
        message_payload: dict,
        access_token: str | None = None,
        instagram_account_id: str | None = None,
    ):
        token, account_id = self._resolve_credentials(
            access_token,
            instagram_account_id,
        )

        if not recipient_id or not recipient_id.strip():
            raise ValueError("Recipient ID is required.")

        payload = {
            "recipient": {
                "id": recipient_id.strip()
            },
            "message": message_payload
        }

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                self._messages_url(account_id),
                json=payload,
                params={
                    "access_token": token
                }
            )

        self._check_response(response)
        return response.json()

    # --------------------------------------------------
    # 3. GET CONNECTED INSTAGRAM ACCOUNTS
    # --------------------------------------------------

    async def get_assigned_instagram_accounts(
        self,
        access_token: str | None = None,
    ):
        token, _ = self._resolve_credentials(access_token)

        url = f"{self.base_url}/me/assigned_instagram_accounts"

        params = {
            "fields": "id,username",
            "access_token": token
        }

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                url,
                params=params
            )

            self._check_response(response)
            data = response.json()

        return data.get("data", [])

    # --------------------------------------------------
    # 4. CHECK KEYWORD
    # --------------------------------------------------

    @staticmethod
    def contains_keyword(
        comment_text: str,
        keyword: str
    ) -> bool:

        if not comment_text or not keyword:
            return False

        return keyword.strip().casefold() in comment_text.casefold()

    # --------------------------------------------------
    # 5. SEND TEXT DIRECT MESSAGE
    # --------------------------------------------------

    async def send_direct_message(
        self,
        recipient_id: str,
        message: str,
        access_token: str | None = None,
        instagram_account_id: str | None = None,
    ):
        if not message or not message.strip():
            raise ValueError("Message cannot be empty.")

        return await self._send_message_payload(
            recipient_id,
            {
                "text": message.strip()
            },
            access_token,
            instagram_account_id,
        )

    # --------------------------------------------------
    # 6. SEND PROPERTY IMAGE
    # --------------------------------------------------

    async def send_image(
        self,
        recipient_id: str,
        image_url: str,
        access_token: str | None = None,
        instagram_account_id: str | None = None,
    ):
        if not image_url or not image_url.startswith("https://"):
            raise ValueError(
                "Image must have a publicly accessible HTTPS URL."
            )

        return await self._send_message_payload(
            recipient_id,
            {
                "attachment": {
                    "type": "image",
                    "payload": {
                        "url": image_url,
                        "is_reusable": True
                    }
                }
            },
            access_token,
            instagram_account_id,
        )

    # --------------------------------------------------
    # 7. SEND MULTIPLE PROPERTY IMAGES
    # --------------------------------------------------

    async def send_multiple_images(
        self,
        recipient_id: str,
        image_urls: list[str],
        access_token: str | None = None,
        instagram_account_id: str | None = None,
    ):
        if not image_urls:
            raise ValueError("At least one image is required.")

        results = []

        for image_url in image_urls:
            result = await self.send_image(
                recipient_id,
                image_url,
                access_token,
                instagram_account_id,
            )
            results.append(result)

        return results

    # --------------------------------------------------
    # 8. SEND PROPERTY VIDEO
    # --------------------------------------------------

    async def send_video(
        self,
        recipient_id: str,
        video_url: str,
        access_token: str | None = None,
        instagram_account_id: str | None = None,
    ):
        if not video_url or not video_url.startswith("https://"):
            raise ValueError(
                "Video must have a publicly accessible HTTPS URL."
            )

        return await self._send_message_payload(
            recipient_id,
            {
                "attachment": {
                    "type": "video",
                    "payload": {
                        "url": video_url,
                        "is_reusable": True
                    }
                }
            },
            access_token,
            instagram_account_id,
        )

    # --------------------------------------------------
    # 9. SEND BUTTON TEMPLATE
    # --------------------------------------------------

    async def send_button_template(
        self,
        recipient_id: str,
        message: str,
        buttons: list[dict],
        access_token: str | None = None,
        instagram_account_id: str | None = None,
    ):
        if not message or not message.strip():
            raise ValueError("Button message cannot be empty.")

        if len(message) > 640:
            raise ValueError(
                "Button template text cannot exceed 640 characters."
            )

        if not buttons or len(buttons) > 3:
            raise ValueError(
                "Instagram button templates require 1 to 3 buttons."
            )

        validated_buttons = []

        for button in buttons:
            title = button.get("title")
            button_payload = button.get("payload")

            if not title or not button_payload:
                raise ValueError(
                    "Every postback button needs a title and payload."
                )

            if len(title) > 20:
                raise ValueError(
                    "Button titles cannot exceed 20 characters."
                )

            validated_buttons.append({
                "type": "postback",
                "title": title,
                "payload": button_payload
            })

        return await self._send_message_payload(
            recipient_id,
            {
                "attachment": {
                    "type": "template",
                    "payload": {
                        "template_type": "button",
                        "text": message.strip(),
                        "buttons": validated_buttons
                    }
                }
            },
            access_token,
            instagram_account_id,
        )

    # --------------------------------------------------
    # 10. SEND QUICK REPLIES
    # --------------------------------------------------

    async def send_quick_replies(
        self,
        recipient_id: str,
        message: str,
        quick_replies: list[dict],
        access_token: str | None = None,
        instagram_account_id: str | None = None,
    ):
        if not message or not message.strip():
            raise ValueError("Quick reply message cannot be empty.")

        if not quick_replies or len(quick_replies) > 13:
            raise ValueError(
                "Instagram supports between 1 and 13 quick replies."
            )

        validated_replies = []

        for reply in quick_replies:
            title = reply.get("title")
            reply_payload = reply.get("payload")

            if not title or not reply_payload:
                raise ValueError(
                    "Every quick reply requires a title and payload."
                )

            if len(title) > 20:
                raise ValueError(
                    f"Quick reply title '{title}' exceeds 20 characters."
                )

            if len(reply_payload) > 1000:
                raise ValueError(
                    "Quick reply payload cannot exceed 1000 characters."
                )

            validated_replies.append({
                "content_type": "text",
                "title": title,
                "payload": reply_payload
            })

        return await self._send_message_payload(
            recipient_id,
            {
                "text": message.strip(),
                "quick_replies": validated_replies
            },
            access_token,
            instagram_account_id,
        )

    # --------------------------------------------------
    # 11. SEND PUBLIC COMMENT REPLY
    # --------------------------------------------------

    async def send_public_comment_reply(
        self,
        comment_id: str,
        message: str,
        access_token: str | None = None,
    ):
        token, _ = self._resolve_credentials(access_token)

        if not comment_id or not comment_id.strip():
            raise ValueError("Comment ID is required.")

        if not message or not message.strip():
            raise ValueError("Reply message cannot be empty.")

        url = (
            f"{self.base_url}/"
            f"{comment_id.strip()}/replies"
        )

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                url,
                params={
                    "access_token": token
                },
                data={
                    "message": message.strip()
                }
            )

        self._check_response(response)
        return response.json()

    # --------------------------------------------------
    # 12. HANDLE INSTAGRAM API ERRORS
    # --------------------------------------------------

    @staticmethod
    def _check_response(response):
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


instagram_service = InstagramService()
