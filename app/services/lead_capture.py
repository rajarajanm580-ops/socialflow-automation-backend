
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

    LIST_FIELDS = {
        "requirements",
        "required_features",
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

        if not customer_id:
            raise ValueError("Customer ID is required.")

        if customer_id not in self._loaded_customers:

            saved_lead = lead_repository.get_lead(customer_id)

            if saved_lead:
                lead = self._default_lead(customer_id)
                lead.update(saved_lead)

                for field in self.LIST_FIELDS:
                    value = lead.get(field)

                    if value is None:
                        lead[field] = []
                    elif isinstance(value, str):
                        lead[field] = [value] if value.strip() else []

                self.leads[customer_id] = lead

            else:
                self.leads[customer_id] = self._default_lead(
                    customer_id
                )

            self._loaded_customers.add(customer_id)

        return self.leads[customer_id]

    def get_lead(self, customer_id: str) -> dict:
        return self.create_lead(customer_id)

    def _merge_list(
        self,
        existing: list,
        value: Any,
    ) -> list:

        new_items = value if isinstance(value, list) else [value]

        result = list(existing or [])

        for item in new_items:
            if item is None:
                continue

            item = str(item).strip()

            if item and item not in result:
                result.append(item)

        return result

    def _apply_field(
        self,
        lead: dict,
        field: str,
        value: Any,
    ) -> None:

        if field not in self.ALLOWED_FIELDS:
            raise ValueError(f"Invalid lead field: {field}")

        if value is None or value == "":
            return

        if field in self.LIST_FIELDS:
            lead[field] = self._merge_list(
                lead.get(field, []),
                value,
            )
            return

        if field in {"team_size", "daily_enquiries"}:
            if isinstance(value, bool):
                raise ValueError(f"{field} must be a non-negative integer.")

            try:
                value = int(value)
            except (TypeError, ValueError):
                raise ValueError(
                    f"{field} must be a non-negative integer."
                )

            if value < 0:
                raise ValueError(
                    f"{field} must be a non-negative integer."
                )

        if field == "lead_status":
            value = str(value).upper()

        lead[field] = value

    def update_lead(
        self,
        customer_id: str,
        field: str,
        value: Any,
    ) -> dict:

        lead = self.create_lead(customer_id)

        self._apply_field(
            lead,
            field,
            value,
        )

        lead_repository.save_lead(lead)

        return lead

    def update_lead_details(
        self,
        customer_id: str,
        details: dict[str, Any],
    ) -> dict:

        if not isinstance(details, dict):
            raise ValueError("Lead details must be a dictionary.")

        lead = self.create_lead(customer_id)

        for field, value in details.items():

            if field not in self.ALLOWED_FIELDS:
                continue

            self._apply_field(
                lead,
                field,
                value,
            )

        # Persist all supplied updates together.
        lead_repository.save_lead(lead)

        return lead

    def get_all_leads(self) -> list[dict]:
        return lead_repository.get_all_leads()


lead_capture = LeadCapture()
