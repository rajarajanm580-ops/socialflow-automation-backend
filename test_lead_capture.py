
from typing import Any

from app.services.lead_repository import lead_repository


class LeadCapture:

    ALLOWED_FIELDS = {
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
        "expected_timeline",
        "lead_status",
    }

    def __init__(self):
        self.leads: dict[str, dict[str, Any]] = {}
        self._loaded_customers: set[str] = set()

    def _default_lead(self, customer_id: str) -> dict:
        return {
            "customer_id": customer_id,
            "customer_name": None,
            "interested_service": None,
            "budget": None,
            "preferred_location": None,
            "contact_number": None,
            "requirements": [],
            "team_size": None,
            "daily_enquiries": None,
            "current_crm": None,
            "required_features": [],
            "expected_timeline": None,
            "lead_status": "NEW",
        }

    def create_lead(self, customer_id: str) -> dict:

        if customer_id not in self._loaded_customers:

            saved_lead = lead_repository.get_lead(customer_id)

            if saved_lead:
                self.leads[customer_id] = saved_lead
            else:
                self.leads[customer_id] = self._default_lead(
                    customer_id
                )

            self._loaded_customers.add(customer_id)

        return self.leads[customer_id]

    def get_lead(self, customer_id: str) -> dict:
        return self.create_lead(customer_id)

    def update_lead(
        self,
        customer_id: str,
        field: str,
        value: Any,
    ) -> dict:

        if field not in self.ALLOWED_FIELDS:
            raise ValueError("Invalid lead field")

        if value is None or value == "":
            return self.get_lead(customer_id)

        lead = self.create_lead(customer_id)

        if field in ("requirements", "required_features"):

            new_items = (
                value if isinstance(value, list) else [value]
            )

            if not isinstance(lead.get(field), list):
                lead[field] = []

            for item in new_items:
                if item and item not in lead[field]:
                    lead[field].append(item)

        elif field == "preferred_location":

            existing = lead.get("preferred_location")

            if existing:
                existing_locations = [
                    item.strip().lower()
                    for item in existing.split(";")
                ]

                if str(value).strip().lower() not in existing_locations:
                    lead["preferred_location"] = (
                        f"{existing}; {value}"
                    )
            else:
                lead["preferred_location"] = value

        elif field in ("team_size", "daily_enquiries"):

            try:
                value = int(value)
            except (ValueError, TypeError):
                raise ValueError(
                    f"{field} must be a valid integer"
                )

            if value < 0:
                raise ValueError(
                    f"{field} cannot be negative"
                )

            lead[field] = value

        else:
            lead[field] = value

        lead_repository.save_lead(lead)

        return lead

    def update_lead_details(
        self,
        customer_id: str,
        details: dict[str, Any],
    ) -> dict:

        lead = self.create_lead(customer_id)

        for field, value in details.items():

            if field not in self.ALLOWED_FIELDS:
                continue

            if value is None or value == "":
                continue

            self.update_lead(
                customer_id,
                field,
                value,
            )

        return lead

    def get_all_leads(self) -> list[dict]:
        return lead_repository.get_all_leads()


lead_capture = LeadCapture()
