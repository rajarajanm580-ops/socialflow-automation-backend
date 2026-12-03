
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select

from app.database.connection import engine
from app.models.instagram_connection import InstagramConnection
from app.services.instagram_token_crypto import instagram_token_crypto


class InstagramConnectionService:
    """Manage encrypted Instagram connections for CRM Lite tenants."""

    def _get_engine(self):
        if engine is None:
            raise RuntimeError("SocialFlow database is not configured.")
        return engine

    def save_connection(
        self,
        tenant_id: str,
        instagram_account_id: str,
        access_token: str,
        instagram_username: str | None = None,
        meta_user_id: str | None = None,
        facebook_page_id: str | None = None,
        expires_in: int | None = None,
        scopes: list[str] | None = None,
    ) -> InstagramConnection:

        if not tenant_id or not tenant_id.strip():
            raise ValueError("Tenant ID is required.")

        if not instagram_account_id or not instagram_account_id.strip():
            raise ValueError("Instagram account ID is required.")

        if not access_token:
            raise ValueError("Instagram access token is required.")

        db_engine = self._get_engine()
        tenant_id = tenant_id.strip()
        instagram_account_id = instagram_account_id.strip()

        encrypted_token = instagram_token_crypto.encrypt(access_token)

        now = datetime.now(timezone.utc)
        expires_at = (
            now + timedelta(seconds=expires_in)
            if expires_in and expires_in > 0
            else None
        )

        with Session(db_engine) as session:
            # An Instagram account must not silently move between tenants.
            existing_account = session.exec(
                select(InstagramConnection).where(
                    InstagramConnection.instagram_account_id
                    == instagram_account_id
                )
            ).all()

            for existing in existing_account:
                if existing.tenant_id != tenant_id:
                    raise ValueError(
                        "This Instagram account is already connected "
                        "to another CRM tenant."
                    )

            connection = session.exec(
                select(InstagramConnection).where(
                    InstagramConnection.tenant_id == tenant_id,
                    InstagramConnection.instagram_account_id
                    == instagram_account_id,
                )
            ).first()

            if connection is None:
                connection = InstagramConnection(
                    tenant_id=tenant_id,
                    instagram_account_id=instagram_account_id,
                    encrypted_access_token=encrypted_token,
                )

            connection.instagram_username = instagram_username
            connection.meta_user_id = meta_user_id
            connection.facebook_page_id = facebook_page_id
            connection.encrypted_access_token = encrypted_token
            connection.token_expires_at = expires_at
            connection.scopes = (
                ",".join(scopes) if scopes else None
            )
            connection.is_active = True
            connection.updated_at = now

            session.add(connection)
            session.commit()
            session.refresh(connection)

            return connection

    def get_connection_by_account(
        self,
        instagram_account_id: str,
    ) -> InstagramConnection | None:

        if not instagram_account_id:
            return None

        db_engine = self._get_engine()

        with Session(db_engine) as session:
            matches = session.exec(
                select(InstagramConnection).where(
                    InstagramConnection.instagram_account_id
                    == instagram_account_id,
                    InstagramConnection.is_active.is_(True),
                )
            ).all()

            if len(matches) > 1:
                raise RuntimeError(
                    "Instagram account is associated with multiple tenants."
                )

            if not matches:
                return None

            return matches[0]

    def get_tenant_connections(
        self,
        tenant_id: str,
    ) -> list[InstagramConnection]:

        if not tenant_id:
            raise ValueError("Tenant ID is required.")

        db_engine = self._get_engine()

        with Session(db_engine) as session:
            return session.exec(
                select(InstagramConnection).where(
                    InstagramConnection.tenant_id == tenant_id,
                    InstagramConnection.is_active.is_(True),
                )
            ).all()

    def get_access_token(
        self,
        instagram_account_id: str,
    ) -> str | None:

        connection = self.get_connection_by_account(
            instagram_account_id
        )

        if connection is None:
            return None

        return instagram_token_crypto.decrypt(
            connection.encrypted_access_token
        )

    def disconnect_account(
        self,
        tenant_id: str,
        instagram_account_id: str,
    ) -> bool:

        db_engine = self._get_engine()

        with Session(db_engine) as session:
            connection = session.exec(
                select(InstagramConnection).where(
                    InstagramConnection.tenant_id == tenant_id,
                    InstagramConnection.instagram_account_id
                    == instagram_account_id,
                )
            ).first()

            if connection is None:
                return False

            connection.is_active = False
            connection.updated_at = datetime.now(timezone.utc)

            session.add(connection)
            session.commit()

            return True


instagram_connection_service = InstagramConnectionService()
