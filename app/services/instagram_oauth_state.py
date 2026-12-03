
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select

from app.database.connection import engine
from app.models.instagram_connection import InstagramOAuthState


class InstagramOAuthStateService:
    """Persist secure, single-use OAuth states for CRM Lite tenants."""

    STATE_EXPIRY_MINUTES = 10

    def create_state(self, tenant_id: str) -> str:
        if not tenant_id or not tenant_id.strip():
            raise ValueError("Tenant ID is required.")

        if engine is None:
            raise RuntimeError("SocialFlow database is not configured.")

        raw_state = secrets.token_urlsafe(32)
        state_hash = hashlib.sha256(
            raw_state.encode("utf-8")
        ).hexdigest()

        now = datetime.now(timezone.utc)

        record = InstagramOAuthState(
            state_hash=state_hash,
            tenant_id=tenant_id.strip(),
            expires_at=now + timedelta(
                minutes=self.STATE_EXPIRY_MINUTES
            ),
        )

        with Session(engine) as session:
            session.add(record)
            session.commit()

        # Return the raw state only to the OAuth initiation caller.
        return raw_state

    def consume_state(self, raw_state: str) -> str | None:
        """Validate and consume a state exactly once."""

        if not raw_state or not raw_state.strip():
            return None

        if engine is None:
            raise RuntimeError("SocialFlow database is not configured.")

        state_hash = hashlib.sha256(
            raw_state.encode("utf-8")
        ).hexdigest()

        now = datetime.now(timezone.utc)

        with Session(engine) as session:
            statement = (
                select(InstagramOAuthState)
                .where(
                    InstagramOAuthState.state_hash == state_hash,
                    InstagramOAuthState.consumed_at.is_(None),
                )
                .with_for_update()
            )

            record = session.exec(statement).first()

            if record is None:
                return None

            expires_at = record.expires_at

            # Handle database timestamps that may be returned
            # without timezone information.
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(
                    tzinfo=timezone.utc
                )

            if expires_at <= now:
                return None

            tenant_id = record.tenant_id

            record.consumed_at = now
            session.add(record)
            session.commit()

            return tenant_id


instagram_oauth_state_service = InstagramOAuthStateService()
