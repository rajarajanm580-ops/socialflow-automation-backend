
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import SQLModel, Field


def utc_now():
    return datetime.now(timezone.utc)


class ConversationState(SQLModel, table=True):

    __tablename__ = "conversationstate"

    customer_id: str = Field(primary_key=True)

    state: str

    context: dict[str, Any] = Field(
        default_factory=dict,
        sa_type=JSONB
    )

    updated_at: datetime = Field(
        default_factory=utc_now
    )
