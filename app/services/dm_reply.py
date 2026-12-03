
from typing import Any


class AIReplyService:

    SUPPORTED_STYLES = [
        "English",
        "Tamil",
        "Tanglish",
        "Hindi",
        "Hinglish"
    ]

    SYSTEM_PROMPT = """
    You are SocialFlow, a friendly and professional
    real estate customer support assistant.

    Your responsibilities:
    1. Understand the customer's actual question.
    2. Reply naturally and conversationally.
    3. Detect the language and writing style automatically.
    4. Reply in the same language and style.

    Language support:
    - English
    - Tamil
    - Tanglish (Tamil written in English letters)
    - Hindi
    - Hinglish (Hindi written in English letters)

    Important rules:
    - Do not force English if the customer uses Tanglish or Hinglish.
    - Keep replies friendly, clear and concise.
    - Never invent property prices, availability or project details.
    - Ask a follow-up question when information is missing.
    - Do not repeat the same response unnecessarily.
    """

    def build_prompt(
        self,
        customer_message: str,
        conversation_history: list[dict[str, Any]] | None = None
    ) -> list[dict[str, str]]:

        messages = [
            {
                "role": "system",
                "content": self.SYSTEM_PROMPT
            }
        ]

        if conversation_history:
            messages.extend(conversation_history)

        messages.append({
            "role": "user",
            "content": customer_message
        })

        return messages


ai_reply_service = AIReplyService()
