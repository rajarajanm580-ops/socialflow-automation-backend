
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import SQLModel, Field


def utc_now():
    return datetime.now(timezone.utc)


class FollowUpRequest(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)

    customer_id: str = Field(index=True)
    lead_id: Optional[int] = Field(default=None, index=True)

    customer_name: Optional[str] = None
    contact_number: str

    request_type: str = Field(index=True)

    property_id: Optional[int] = None
    property_name: Optional[str] = None

    preferred_date: Optional[str] = None
    preferred_time: Optional[str] = None

    customer_notes: Optional[str] = None

    consent_to_contact: bool = False

    status: str = Field(default="PENDING", index=True)
    staff_notes: Optional[str] = None
    assigned_to: Optional[str] = None

    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
