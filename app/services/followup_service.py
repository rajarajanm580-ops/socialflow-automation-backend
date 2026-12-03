
from datetime import datetime, timezone

from sqlmodel import Session

from app.database.connection import engine
from app.models.followup import FollowUpRequest


class FollowUpService:

    def create_request(
        self,
        customer_id: str,
        contact_number: str,
        request_type: str,
        customer_name: str = None,
        lead_id: int = None,
        property_id: int = None,
        property_name: str = None,
        preferred_date: str = None,
        preferred_time: str = None,
        customer_notes: str = None,
        consent_to_contact: bool = False,
    ):

        if engine is None:
            raise RuntimeError("Database is not configured.")

        if request_type not in {"SITE_VISIT", "CALLBACK"}:
            raise ValueError("Invalid follow-up request type.")

        if not contact_number or not contact_number.strip():
            raise ValueError("Contact number is required.")

        if not consent_to_contact:
            raise ValueError("Customer consent is required.")

        request = FollowUpRequest(
            customer_id=customer_id,
            contact_number=contact_number.strip(),
            request_type=request_type,
            customer_name=customer_name,
            lead_id=lead_id,
            property_id=property_id,
            property_name=property_name,
            preferred_date=preferred_date,
            preferred_time=preferred_time,
            customer_notes=customer_notes,
            consent_to_contact=True,
            status="PENDING",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        with Session(engine) as session:
            session.add(request)
            session.commit()
            session.refresh(request)

            return request


followup_service = FollowUpService()
