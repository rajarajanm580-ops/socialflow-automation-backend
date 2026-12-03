
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import SQLModel, Field
from sqlalchemy.dialects.postgresql import JSONB


def utc_now():
    return datetime.now(timezone.utc)


class Lead(SQLModel, table=True):

    id: Optional[int] = Field(default=None, primary_key=True)

    customer_id: str = Field(index=True)

    customer_name: Optional[str] = None
    interested_service: Optional[str] = None
    budget: Optional[str] = None
    preferred_location: Optional[str] = None
    contact_number: Optional[str] = None

    # Existing PostgreSQL VARCHAR column
    requirements: str = ""

    # Existing PostgreSQL INTEGER columns
    team_size: Optional[int] = None
    daily_enquiries: Optional[int] = None

    current_crm: Optional[str] = None

    # PostgreSQL JSONB column: stored as a real JSON array
    required_features: list[str] = Field(
        default_factory=list,
        sa_type=JSONB
    )

    expected_timeline: Optional[str] = None

    lead_status: str = "NEW"

    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
