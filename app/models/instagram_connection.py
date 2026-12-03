
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import UniqueConstraint
from sqlmodel import SQLModel, Field


def utc_now():
    return datetime.now(timezone.utc)


class InstagramConnection(SQLModel, table=True):
    """Stores one Instagram account connected by a CRM Lite tenant."""

    __tablename__ = "instagramconnection"

    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "instagram_account_id",
            name="uq_instagram_tenant_account",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)

    tenant_id: str = Field(index=True, max_length=255)

    instagram_account_id: str = Field(index=True, max_length=255)
    instagram_username: Optional[str] = Field(default=None, max_length=255)

    meta_user_id: Optional[str] = Field(default=None, max_length=255)
    facebook_page_id: Optional[str] = Field(default=None, max_length=255)

    encrypted_access_token: str

    token_expires_at: Optional[datetime] = None

    scopes: Optional[str] = None

    is_active: bool = Field(default=True, index=True)

    connected_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class InstagramOAuthState(SQLModel, table=True):
    """Stores one-time OAuth states linked to CRM Lite tenants."""

    __tablename__ = "instagramoauthstate"

    id: Optional[int] = Field(default=None, primary_key=True)

    state_hash: str = Field(unique=True, index=True, max_length=64)

    tenant_id: str = Field(index=True, max_length=255)

    expires_at: datetime
    consumed_at: Optional[datetime] = None

    created_at: datetime = Field(default_factory=utc_now)
