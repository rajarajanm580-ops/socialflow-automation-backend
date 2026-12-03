
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import SQLModel, Field


def utc_now():
    return datetime.now(timezone.utc)


class RealEstateProject(SQLModel, table=True):
    __tablename__ = "realestateproject"

    id: Optional[int] = Field(default=None, primary_key=True)

    project_name: str
    project_type: str

    district: Optional[str] = Field(default=None, index=True)
    location: str

    area_locality: Optional[str] = None
    description: Optional[str] = None

    starting_price: float = 0

    photo_urls: Optional[list] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )

    is_demo: bool = Field(default=False, index=True)
    status: str = "ACTIVE"

    created_at: datetime = Field(default_factory=utc_now)


class PropertyInventory(SQLModel, table=True):
    __tablename__ = "propertyinventory"

    id: Optional[int] = Field(default=None, primary_key=True)

    project_id: Optional[int] = Field(
        default=None,
        foreign_key="realestateproject.id",
        index=True,
    )

    property_name: str
    property_type: str

    area_sqft: Optional[float] = None
    bhk: Optional[int] = None

    price: float
    rate_per_sqft: Optional[float] = None

    photo_urls: Optional[list] = Field(
        default=None,
        sa_column=Column(JSONB, nullable=True),
    )

    availability_status: str = "AVAILABLE"
    description: Optional[str] = None

    # Assigned broker details for this specific property
    broker_name: Optional[str] = None
    broker_phone: Optional[str] = None
    property_address: Optional[str] = None
    map_location_url: Optional[str] = None

    created_at: datetime = Field(default_factory=utc_now)


class SiteVisitBooking(SQLModel, table=True):
    __tablename__ = "sitevisitbooking"

    id: Optional[int] = Field(default=None, primary_key=True)

    lead_id: int = Field(
        foreign_key="lead.id",
        index=True,
    )

    property_id: int = Field(
        foreign_key="propertyinventory.id",
        index=True,
    )

    customer_id: str = Field(index=True)

    preferred_visit_at: datetime

    booking_status: str = Field(
        default="REQUESTED",
        index=True,
    )

    notes: Optional[str] = None

    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
