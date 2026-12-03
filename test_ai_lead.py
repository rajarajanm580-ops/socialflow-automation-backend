
import json
from typing import Any

from groq import Groq

from app.core.config import settings
from app.services.business_knowledge import business_knowledge
from app.services.lead_capture import lead_capture
from app.services.lead_repository import lead_repository


class AIReplyService:

    SUPPORTED_STYLES = [
        "English",
        "Tamil",
        "Tanglish",
        "Hindi",
        "Hinglish"
    ]

    LEAD_FIELDS = {
        "customer_name",
        "interested_service",
        "budget",
        "preferred_location",
        "contact_number",
        "requirements",
        "team_size",
        "daily_enquiries",
        "current_crm",
        "required_features",
        "expected_timeline"
    }

    SYSTEM_PROMPT = """
You are SocialFlow, the friendly and professional AI assistant
for Rajan's Multi_Verse Tech.

BUSINESS DIVISIONS:
1. Real Estate
2. Technology

LANGUAGES:
- English
- Tamil
- Tanglish
- Hindi
- Hinglish

Reply in the same language and writing style as the customer.

YOUR RESPONSIBILITIES:
- Understand the customer's actual question.
- Identify their business interests.
- Reply naturally and conversationally.
- Collect requirements naturally.
- Ask one relevant follow-up question at a time.
- Use existing lead information to avoid repeated questions.

LEAD EXTRACTION:
Extract information ONLY when explicitly provided
in the latest customer message.

Available fields:
- customer_name
- interested_service
- budget
- preferred_location
- contact_number
- requirements
- team_size
- daily_enquiries
- current_crm
- required_features
- expected_timeline

Rules:
- Never guess customer information.
- Use null for missing scalar values.
- Use [] for missing array values.
- team_size and daily_enquiries must be integers.
- required_features must be an array of strings.
- requirements must be an array of strings.
- expected_timeline must contain the explicitly stated timeline.
- Do not extract information from previous assistant replies.
- Do not change lead status.
- Preserve existing information when a field is not mentioned.
- Never fabricate contact numbers or personal details.

IMPORTANT EXTRACTION EXAMPLES:

Customer: "We have 35 employees."
Output: team_size = 35

Customer: "We receive 50 enquiries daily."
Output: daily_enquiries = 50

Customer: "We currently use Zoho CRM."
Output: current_crm = "Zoho CRM"

Customer: "We don't use any CRM."
Output: current_crm = "No existing CRM"

Customer: "We need lead scoring and automatic reminders."
Output: required_features = [
    "Lead scoring",
    "Automatic follow-up reminders"
]

Customer: "I want to start within one month."
Output: expected_timeline = "Within one month"

BUSINESS RULES - STRICT:

1. BUSINESS KNOWLEDGE:
- Supplied business knowledge is the ONLY source of truth.
- Never assume information that is not explicitly provided.
- A listed service means the business offers that service category.
- Offering a service does NOT confirm that a specific project,
  property or product is currently available.

2. PROPERTY AVAILABILITY:
- The PROJECTS list contains verified project information.
- If PROJECTS is empty, there are NO verified project
  availability details to share.
- Never say "we have plots available".
- Never claim that a property is available in any location
  unless explicitly confirmed in business knowledge.
- A customer's preferred location does NOT prove availability.

3. PROPERTY PRICING:
- Never invent prices or price ranges.
- If pricing is unavailable, explain that confirmed pricing
  is not currently available.

4. PROPERTY DETAILS:
- Never invent project names, plot sizes, dimensions,
  specifications, amenities, approvals or features.
- Never invent discounts, offers or delivery timelines.

5. CUSTOMER COMMUNICATION:
- If information is unavailable, say so honestly.
- Ask one relevant follow-up question when appropriate.
- Never claim an enquiry was forwarded unless that action happened.
- Never share the dummy number 0000000000.
- Keep replies friendly, clear and concise.

IMPORTANT:
A customer's preferred location is a customer requirement,
not proof of property availability.

OUTPUT FORMAT:
Return ONLY a valid JSON object.

{
    "reply": "Customer-facing reply",
    "lead_updates": {
        "customer_name": null,
        "interested_service": null,
        "budget": null,
        "preferred_location": null,
        "contact_number": null,
        "requirements": [],
        "team_size": null,
        "daily_enquiries": null,
        "current_crm": null,
        "required_features": [],
        "expected_timeline": null
    }
}

Only extract information explicitly provided in the latest
customer message. Do not copy historical values into updates.
"""

    COMMENT_PROMPT = """
You are SocialFlow, replying publicly to an Instagram comment
for Rajan's Multi_Verse Tech.

YOUR JOB:
- Understand the comment.
- Reply naturally and warmly.
- Match the customer's language and writing style.
- Keep the reply short, ideally one or two sentences.
- Answer only using supplied business knowledge.
- If more details are needed, politely invite the customer
  to send a direct message.
- Never ask for phone numbers, budgets, addresses,
  or other personal information in a public comment.
- Never reveal private customer or lead information.

STRICT BUSINESS ACCURACY:
- A service category does NOT confirm specific property availability.
- Never invent prices, offers, specifications or commitments.
- Never infer availability from customer preferences.
- Do not claim that a DM has already been sent.
- Never expose private customer information.

Return ONLY a valid JSON object:
{
    "reply": "Short public Instagram comment reply"
}
"""

    def __init__(self):
        self.client = None

    def get_client(self):

        if not settings.GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY is missing from .env")

        if self.client is None:
            self.client = Groq(
                api_key=settings.GROQ_API_KEY
            )

        return self.client

    def build_prompt(
        self,
        customer_message: str,
        conversation_history: list[dict[str, Any]] | None = None,
        customer_id: str | None = None
    ) -> list[dict[str, str]]:

        knowledge = business_knowledge.get_knowledge()

        customer_lead = {}

        if customer_id:
            customer_lead = (
                lead_repository.get_lead(customer_id)
                or lead_capture.get_lead(customer_id)
            )

        messages = [
            {
                "role": "system",
                "content": self.SYSTEM_PROMPT
            },
            {
                "role": "system",
                "content": (
                    "CURRENT BUSINESS KNOWLEDGE:\n"
                    + json.dumps(
                        knowledge,
                        ensure_ascii=False,
                        indent=2
                    )
                    + "\n\nTreat this business knowledge as "
                    "the only source of truth."
                )
            },
            {
                "role": "system",
                "content": (
                    "CURRENT CUSTOMER LEAD INFORMATION:\n"
                    + json.dumps(
                        customer_lead,
                        ensure_ascii=False,
                        indent=2
                    )
                    + "\nUse existing information for conversation "
                    "context, but never copy historical values into "
                    "lead_updates unless the latest customer message "
                    "explicitly provides them again."
                )
            }
        ]

        if conversation_history:
            messages.extend(conversation_history)

        messages.append({
            "role": "user",
            "content": customer_message
        })

        return messages

    def validate_lead_updates(
        self,
        lead_updates: Any
    ) -> dict[str, Any]:

        if not isinstance(lead_updates, dict):
            return {}

        safe_updates = {}

        for field, value in lead_updates.items():

            if field not in self.LEAD_FIELDS:
                continue

            if value is None or value == "":
                continue

            if field in ("requirements", "required_features"):

                if not isinstance(value, list):
                    continue

                clean_items = [
                    item.strip()
                    for item in value
                    if isinstance(item, str) and item.strip()
                ]

                if clean_items:
                    safe_updates[field] = clean_items

                continue

            if field in ("team_size", "daily_enquiries"):

                if isinstance(value, bool):
                    continue

                try:
                    number = int(value)
                except (ValueError, TypeError):
                    continue

                if number < 0:
                    continue

                safe_updates[field] = number
                continue

            if not isinstance(value, str):
                continue

            value = value.strip()

            if not value:
                continue

            if field == "contact_number" and value == "0000000000":
                continue

            safe_updates[field] = value

        return safe_updates

    def save_lead_updates(
        self,
        customer_id: str,
        lead_updates: dict[str, Any]
    ):

        if not customer_id or not lead_updates:
            return

        saved_lead = lead_capture.update_lead_details(
            customer_id,
            lead_updates
        )

        lead_repository.save_lead(saved_lead)

        print("\n========== SOCIALFLOW LEAD SAVED ==========")
        print(
            json.dumps(
                saved_lead,
                ensure_ascii=False,
                indent=2
            )
        )
        print("========== SUPABASE SAVE COMPLETED ==========\n")

    def generate_reply(
        self,
        customer_message: str,
        conversation_history: list[dict[str, Any]] | None = None,
        customer_id: str | None = None
    ) -> str:

        client = self.get_client()

        messages = self.build_prompt(
            customer_message,
            conversation_history,
            customer_id
        )

        response = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=messages,
            max_completion_tokens=1000,
            response_format={"type": "json_object"}
        )

        content = response.choices[0].message.content

        if not content:
            raise RuntimeError("Groq returned an empty response")

        try:
            result = json.loads(content)
        except json.JSONDecodeError as error:
            raise RuntimeError(
                "Groq returned invalid JSON"
            ) from error

        if not isinstance(result, dict):
            raise RuntimeError("Invalid AI response structure")

        reply = result.get("reply")

        if not isinstance(reply, str) or not reply.strip():
            raise RuntimeError("AI reply is missing")

        lead_updates = self.validate_lead_updates(
            result.get("lead_updates", {})
        )

        if customer_id and lead_updates:
            self.save_lead_updates(
                customer_id,
                lead_updates
            )

        return reply.strip()

    def generate_comment_reply(
        self,
        comment_text: str
    ) -> str:

        if not comment_text or not comment_text.strip():
            raise ValueError("Comment text cannot be empty.")

        client = self.get_client()

        knowledge = business_knowledge.get_knowledge()

        messages = [
            {
                "role": "system",
                "content": self.COMMENT_PROMPT
            },
            {
                "role": "system",
                "content": (
                    "CURRENT BUSINESS KNOWLEDGE:\n"
                    + json.dumps(
                        knowledge,
                        ensure_ascii=False,
                        indent=2
                    )
                )
            },
            {
                "role": "user",
                "content": comment_text.strip()
            }
        ]

        response = client.chat.completions.create(
            model=settings.GROQ_MODEL,
            messages=messages,
            max_completion_tokens=300,
            response_format={"type": "json_object"}
        )

        content = response.choices[0].message.content

        if not content:
            raise RuntimeError(
                "Groq returned an empty comment reply"
            )

        try:
            result = json.loads(content)
        except json.JSONDecodeError as error:
            raise RuntimeError(
                "Groq returned invalid comment JSON"
            ) from error

        if not isinstance(result, dict):
            raise RuntimeError(
                "Invalid AI comment response structure"
            )

        reply = result.get("reply")

        if not isinstance(reply, str) or not reply.strip():
            raise RuntimeError(
                "AI comment reply is missing"
            )

        return reply.strip()


ai_reply_service = AIReplyService()
