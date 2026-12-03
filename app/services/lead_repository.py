
import json
from datetime import datetime, timezone
from typing import Any

from sqlmodel import Session, select

from app.database.connection import engine
from app.models.lead import Lead


class LeadRepository:

    ALLOWED_STATUSES = {
        "NEW",
        "CONTACTED",
        "QUALIFIED",
        "SITE_VISIT",
        "NEGOTIATION",
        "BOOKED",
        "LOST"
    }

    def _normalize_list(self, value: Any) -> list[str]:
        """Convert a stored or incoming value into a string list."""

        if value is None:
            return []

        if isinstance(value, str):
            try:
                value = json.loads(value)
            except (json.JSONDecodeError, TypeError):
                value = [value] if value.strip() else []

        if not isinstance(value, list):
            return []

        return [
            item.strip()
            for item in value
            if isinstance(item, str) and item.strip()
        ]

    def get_lead(self, customer_id: str) -> dict | None:

        if engine is None:
            raise RuntimeError("Database is not configured.")

        with Session(engine) as session:
            statement = select(Lead).where(
                Lead.customer_id == customer_id
            )

            db_lead = session.exec(statement).first()

            if db_lead is None:
                return None

            return self._lead_to_dict(db_lead)

    def get_all_leads(self) -> list[dict]:

        if engine is None:
            raise RuntimeError("Database is not configured.")

        with Session(engine) as session:
            statement = select(Lead)
            db_leads = session.exec(statement).all()

            return [
                self._lead_to_dict(lead)
                for lead in db_leads
            ]

    def get_leads_by_status(self, status: str) -> list[dict]:

        if engine is None:
            raise RuntimeError("Database is not configured.")

        status = status.upper()

        if status not in self.ALLOWED_STATUSES:
            raise ValueError("Invalid lead status.")

        with Session(engine) as session:
            statement = select(Lead).where(
                Lead.lead_status == status
            )

            db_leads = session.exec(statement).all()

            return [
                self._lead_to_dict(lead)
                for lead in db_leads
            ]

    def save_lead(self, lead_data: dict) -> Lead:

        if engine is None:
            raise RuntimeError("Database is not configured.")

        customer_id = lead_data.get("customer_id")

        if not customer_id:
            raise ValueError("Customer ID is required.")

        with Session(engine) as session:

            statement = select(Lead).where(
                Lead.customer_id == customer_id
            )

            db_lead = session.exec(statement).first()

            if db_lead is None:
                db_lead = Lead(customer_id=customer_id)

            # Update only fields actually supplied.
            # Missing fields do not overwrite existing information.
            string_fields = [
                "customer_name",
                "interested_service",
                "budget",
                "preferred_location",
                "contact_number",
                "current_crm",
                "expected_timeline"
            ]

            for field in string_fields:
                if field in lead_data:
                    setattr(db_lead, field, lead_data[field])

            if "requirements" in lead_data:
                requirements = self._normalize_list(
                    lead_data["requirements"]
                )

                db_lead.requirements = json.dumps(
                    requirements,
                    ensure_ascii=False
                )

            integer_fields = [
                "team_size",
                "daily_enquiries"
            ]

            for field in integer_fields:
                if field in lead_data:
                    value = lead_data[field]

                    if value is None:
                        setattr(db_lead, field, None)
                    elif isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                        setattr(db_lead, field, value)
                    else:
                        raise ValueError(
                            f"{field} must be a non-negative integer or None."
                        )

            if "required_features" in lead_data:
                db_lead.required_features = self._normalize_list(
                    lead_data["required_features"]
                )

            if "lead_status" in lead_data:
                status = lead_data["lead_status"].upper()

                if status not in self.ALLOWED_STATUSES:
                    raise ValueError("Invalid lead status.")

                db_lead.lead_status = status

            db_lead.updated_at = datetime.now(timezone.utc)

            session.add(db_lead)
            session.commit()
            session.refresh(db_lead)

            return db_lead

    def update_lead_status(
        self,
        customer_id: str,
        status: str
    ) -> dict | None:

        if engine is None:
            raise RuntimeError("Database is not configured.")

        status = status.upper()

        if status not in self.ALLOWED_STATUSES:
            raise ValueError("Invalid lead status.")

        with Session(engine) as session:

            statement = select(Lead).where(
                Lead.customer_id == customer_id
            )

            db_lead = session.exec(statement).first()

            if db_lead is None:
                return None

            db_lead.lead_status = status
            db_lead.updated_at = datetime.now(timezone.utc)

            session.add(db_lead)
            session.commit()
            session.refresh(db_lead)

            return self._lead_to_dict(db_lead)

    def _lead_to_dict(self, lead: Lead) -> dict:

        requirements = self._normalize_list(
            lead.requirements
        )

        required_features = self._normalize_list(
            lead.required_features
        )

        return {
            "customer_id": lead.customer_id,
            "customer_name": lead.customer_name,
            "interested_service": lead.interested_service,
            "budget": lead.budget,
            "preferred_location": lead.preferred_location,
            "contact_number": lead.contact_number,
            "requirements": requirements,
            "team_size": lead.team_size,
            "daily_enquiries": lead.daily_enquiries,
            "current_crm": lead.current_crm,
            "required_features": required_features,
            "expected_timeline": lead.expected_timeline,
            "lead_status": lead.lead_status
        }


lead_repository = LeadRepository()
