
import json
from datetime import datetime, timezone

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
            db_leads = session.exec(select(Lead)).all()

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

            # Preserve existing values when fields are not supplied.
            for field in (
                "customer_name",
                "interested_service",
                "budget",
                "preferred_location",
                "contact_number",
                "team_size",
                "daily_enquiries",
                "current_crm",
                "expected_timeline",
            ):
                if field in lead_data and lead_data[field] is not None:
                    setattr(db_lead, field, lead_data[field])

            if "requirements" in lead_data:
                db_lead.requirements = json.dumps(
                    lead_data["requirements"] or [],
                    ensure_ascii=False
                )

            if "required_features" in lead_data:
                db_lead.required_features = json.dumps(
                    lead_data["required_features"] or [],
                    ensure_ascii=False
                )

            if "lead_status" in lead_data:
                status = str(lead_data["lead_status"]).upper()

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

    def _load_json_list(self, value) -> list:
        if isinstance(value, list):
            return value

        try:
            result = json.loads(value or "[]")
            return result if isinstance(result, list) else []
        except (json.JSONDecodeError, TypeError):
            return []

    def _lead_to_dict(self, lead: Lead) -> dict:
        return {
            "customer_id": lead.customer_id,
            "customer_name": lead.customer_name,
            "interested_service": lead.interested_service,
            "budget": lead.budget,
            "preferred_location": lead.preferred_location,
            "contact_number": lead.contact_number,
            "requirements": self._load_json_list(
                lead.requirements
            ),
            "team_size": lead.team_size,
            "daily_enquiries": lead.daily_enquiries,
            "current_crm": lead.current_crm,
            "required_features": self._load_json_list(
                lead.required_features
            ),
            "expected_timeline": lead.expected_timeline,
            "lead_status": lead.lead_status
        }


lead_repository = LeadRepository()
