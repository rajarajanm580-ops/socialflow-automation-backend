
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from zoneinfo import ZoneInfo

from sqlalchemy import func, text
from sqlmodel import Session, select

from app.models.lead import Lead
from app.models.real_estate import (
    PropertyInventory,
    RealEstateProject,
    SiteVisitBooking,
)


SITE_VISIT_TZ = ZoneInfo("Asia/Kolkata")

OPENING_HOUR = 10
CLOSING_HOUR = 17

SLOT_INTERVAL_HOURS = 1
MAX_BOOKINGS_PER_SLOT = 3

ACTIVE_BOOKING_STATUSES = ("REQUESTED", "CONFIRMED")


class SiteVisitService:
    """Manages site-visit availability and booking requests."""

    def _get_engine(self):
        # Lazy import prevents circular imports.
        from app.database.connection import engine

        if engine is None:
            raise RuntimeError("DATABASE_URL is not configured.")

        return engine

    def _get_local_datetime(self, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError(
                "The preferred visit date/time must include a timezone."
            )

        return value.astimezone(SITE_VISIT_TZ)

    def _get_slot_start(self, value: datetime) -> datetime:
        local_value = self._get_local_datetime(value)

        return local_value.replace(
            minute=0,
            second=0,
            microsecond=0,
        )

    def _validate_visit_time(self, value: datetime) -> datetime:
        local_value = self._get_local_datetime(value)
        now = datetime.now(SITE_VISIT_TZ)

        if local_value <= now:
            raise ValueError("Please choose a future date and time.")

        if not (OPENING_HOUR <= local_value.hour < CLOSING_HOUR):
            raise ValueError(
                "Site visits are available between 10:00 AM and 5:00 PM."
            )

        return local_value

    def _get_broker_details(
        self,
        session: Session,
        property_obj: PropertyInventory,
    ) -> dict:
        """Find an active broker matching the property's project district."""

        project = session.get(
            RealEstateProject,
            property_obj.project_id,
        )

        if project is None or not project.district:
            return {
                "broker_name": None,
                "broker_phone": None,
                "broker_location": None,
            }

        result = session.execute(
            text("""
                SELECT broker_name, phone_number, site_location
                FROM public.sitevisitbroker
                WHERE is_active = TRUE
                  AND LOWER(TRIM(site_location)) =
                      LOWER(TRIM(:district))
                ORDER BY id
                LIMIT 1
            """),
            {"district": project.district},
        ).mappings().first()

        if result is None:
            return {
                "broker_name": None,
                "broker_phone": None,
                "broker_location": None,
            }

        return {
            "broker_name": result["broker_name"],
            "broker_phone": result["phone_number"],
            "broker_location": result["site_location"],
        }

    def _booking_result(
        self,
        session: Session,
        booking,
        property_obj,
        duplicate: bool,
    ) -> dict:
        """Return booking, property, and matching broker details."""

        broker = self._get_broker_details(session, property_obj)

        return {
            "id": booking.id,
            "lead_id": booking.lead_id,
            "property_id": booking.property_id,
            "preferred_visit_at": booking.preferred_visit_at,
            "booking_status": booking.booking_status,
            "duplicate": duplicate,
            "property_name": property_obj.property_name,
            "broker_name": broker["broker_name"],
            "broker_phone": broker["broker_phone"],
            "broker_location": broker["broker_location"],
            "property_address": getattr(
                property_obj, "property_address", None
            ),
            "map_location_url": getattr(
                property_obj, "map_location_url", None
            ),
        }

    def _count_bookings(
        self,
        session: Session,
        property_id: int,
        slot_start: datetime,
    ) -> int:
        slot_end = slot_start + timedelta(hours=SLOT_INTERVAL_HOURS)
        start_utc = slot_start.astimezone(timezone.utc)
        end_utc = slot_end.astimezone(timezone.utc)

        statement = (
            select(func.count())
            .select_from(SiteVisitBooking)
            .where(
                SiteVisitBooking.property_id == property_id,
                SiteVisitBooking.preferred_visit_at >= start_utc,
                SiteVisitBooking.preferred_visit_at < end_utc,
                SiteVisitBooking.booking_status.in_(
                    ACTIVE_BOOKING_STATUSES
                ),
            )
        )

        return session.execute(statement).scalar_one()

    def _lock_slot(
        self,
        session: Session,
        db_engine,
        property_id: int,
        slot_start: datetime,
    ):
        """Serialize simultaneous bookings for the same property slot."""

        if db_engine.dialect.name != "postgresql":
            return

        lock_value = f"{property_id}:{slot_start.isoformat()}"
        lock_key = int.from_bytes(
            sha256(lock_value.encode("utf-8")).digest()[:8],
            byteorder="big",
            signed=True,
        )

        session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": lock_key},
        )

    def get_available_slots(
        self,
        property_id: int,
        visit_date: date,
    ) -> list[dict]:
        """Return available hourly slots for one property."""

        db_engine = self._get_engine()
        now = datetime.now(SITE_VISIT_TZ)

        if visit_date < now.date():
            raise ValueError("Please choose today or a future date.")

        available_slots = []

        with Session(db_engine) as session:
            property_obj = session.get(
                PropertyInventory,
                property_id,
            )

            if property_obj is None:
                raise ValueError(
                    "The selected property could not be found."
                )

            for hour in range(
                OPENING_HOUR,
                CLOSING_HOUR,
                SLOT_INTERVAL_HOURS,
            ):
                slot_start = datetime.combine(
                    visit_date,
                    time(hour=hour),
                    tzinfo=SITE_VISIT_TZ,
                )

                if slot_start <= now:
                    continue

                booked_count = self._count_bookings(
                    session,
                    property_id,
                    slot_start,
                )

                remaining = MAX_BOOKINGS_PER_SLOT - booked_count

                if remaining > 0:
                    available_slots.append({
                        "slot": slot_start,
                        "booked_count": booked_count,
                        "remaining": remaining,
                        "capacity": MAX_BOOKINGS_PER_SLOT,
                    })

        return available_slots

    def create_booking(
        self,
        customer_id: str,
        property_id: int,
        preferred_visit_at: datetime,
    ) -> dict:
        """Create a capacity-checked booking for an existing lead."""

        db_engine = self._get_engine()

        if not customer_id:
            raise ValueError("Customer ID is required.")

        local_visit_at = self._validate_visit_time(
            preferred_visit_at
        )

        slot_start = self._get_slot_start(local_visit_at)
        slot_end = slot_start + timedelta(
            hours=SLOT_INTERVAL_HOURS
        )

        start_utc = slot_start.astimezone(timezone.utc)
        end_utc = slot_end.astimezone(timezone.utc)
        visit_utc = local_visit_at.astimezone(timezone.utc)

        with Session(db_engine) as session:
            lead = session.exec(
                select(Lead).where(
                    Lead.customer_id == customer_id
                )
            ).first()

            if lead is None:
                raise ValueError(
                    "No existing lead was found for this customer. "
                    "Please complete the enquiry first."
                )

            property_obj = session.get(
                PropertyInventory,
                property_id,
            )

            if property_obj is None:
                raise ValueError(
                    "The selected property could not be found "
                    "in inventory."
                )

            self._lock_slot(
                session,
                db_engine,
                property_id,
                slot_start,
            )

            existing_booking = session.exec(
                select(SiteVisitBooking).where(
                    SiteVisitBooking.customer_id == customer_id,
                    SiteVisitBooking.property_id == property_id,
                    SiteVisitBooking.preferred_visit_at >= start_utc,
                    SiteVisitBooking.preferred_visit_at < end_utc,
                    SiteVisitBooking.booking_status.in_(
                        ACTIVE_BOOKING_STATUSES
                    ),
                )
            ).first()

            if existing_booking is not None:
                result = self._booking_result(
                    session,
                    existing_booking,
                    property_obj,
                    True,
                )
                session.rollback()
                return result

            booked_count = self._count_bookings(
                session,
                property_id,
                slot_start,
            )

            if booked_count >= MAX_BOOKINGS_PER_SLOT:
                raise ValueError(
                    "Sorry, this time slot is fully booked. "
                    "Please choose another available slot."
                )

            booking = SiteVisitBooking(
                lead_id=lead.id,
                property_id=property_id,
                customer_id=customer_id,
                preferred_visit_at=visit_utc,
                booking_status="REQUESTED",
            )

            session.add(booking)

            lead.lead_status = "SITE_VISIT"
            lead.updated_at = datetime.now(timezone.utc)
            session.add(lead)

            session.commit()
            session.refresh(booking)

            return self._booking_result(
                session,
                booking,
                property_obj,
                False,
            )


site_visit_service = SiteVisitService()
