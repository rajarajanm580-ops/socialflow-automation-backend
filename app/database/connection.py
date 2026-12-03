
from sqlmodel import SQLModel, create_engine, Session

from app.core.config import settings

# Register existing models
from app.models.followup import FollowUpRequest

from app.models.real_estate import (
    RealEstateProject,
    PropertyInventory,
    SiteVisitBooking,
)

from app.models.lead import Lead

# Register Instagram multi-account models
from app.models.instagram_connection import (
    InstagramConnection,
    InstagramOAuthState,
)


engine = None

if settings.DATABASE_URL:
    engine = create_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True
    )


def get_session():
    if engine is None:
        raise RuntimeError(
            "DATABASE_URL is not configured."
        )

    with Session(engine) as session:
        yield session


def create_db_tables():
    if engine is None:
        raise RuntimeError(
            "DATABASE_URL is not configured."
        )

    SQLModel.metadata.create_all(engine)

