
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import SQLModel, Field


def utc_now():
    return datetime.now(timezone.utc)


class ConversationMessage(SQLModel, table=True):

    id: Optional[int] = Field(
        default=None,
        primary_key=True
    )

    customer_id: str = Field(index=True)

    # CRM ownership and Instagram account association.
    # Nullable to preserve existing conversation records.
    tenant_id: Optional[str] = Field(
        default=None,
        index=True
    )

    instagram_account_id: Optional[str] = Field(
        default=None,
        index=True
    )

    role: str

    content: str

    created_at: datetime = Field(
        default_factory=utc_now,
        index=True
    )
