
from typing import Any


class DMProcessor:

    def extract_messages(
        self,
        event: dict[str, Any]
    ) -> list[dict]:

        extracted_messages = []

        if event.get("object") != "instagram":
            return extracted_messages

        for entry in event.get("entry", []):

            account_id = entry.get("id")

            for messaging in entry.get("messaging", []):

                sender = messaging.get("sender", {})
                recipient = messaging.get("recipient", {})
                message = messaging.get("message", {})

                # Ignore messages sent by our own account
                if message.get("is_echo"):
                    continue

                # Quick replies are handled separately
                # in the webhook postback processing.
                if message.get("quick_reply"):
                    continue

                message_text = message.get("text", "")
                message_id = message.get("mid")
                sender_id = sender.get("id")

                # Ignore non-text messages and invalid events
                if not message_text or not message_id or not sender_id:
                    continue

                extracted_messages.append({
                    "account_id": account_id,
                    "message_id": message_id,
                    "sender_id": sender_id,
                    "recipient_id": recipient.get("id"),
                    "message_text": message_text.strip()
                })

        return extracted_messages


dm_processor = DMProcessor()
