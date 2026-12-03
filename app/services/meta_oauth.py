
import secrets
from urllib.parse import urlencode

import httpx

from app.core.config import settings


class MetaOAuthService:

    # Existing SocialFlow configuration — do not change.
    CRM_LITE_CONFIG_ID = "1860179405121631"

    CRM_LITE_REDIRECT_URI = (
        "https://bunch-girdle-passport.ngrok-free.dev"
        "/api/v1/crm-instagram/callback"
    )

    def __init__(self):
        self.pending_states = set()

    def generate_state(self) -> str:
        """Generate a secure, one-time legacy OAuth state."""
        state = secrets.token_urlsafe(32)
        self.pending_states.add(state)
        return state

    def validate_state(self, state: str) -> bool:
        """Validate and consume legacy OAuth state."""
        if not state or state not in self.pending_states:
            return False

        self.pending_states.remove(state)
        return True

    def _build_login_url(
        self,
        state: str,
        config_id: str,
        redirect_uri: str,
    ) -> str:

        if not settings.META_APP_ID:
            raise ValueError("META_APP_ID is missing")

        if not config_id:
            raise ValueError("Meta configuration ID is missing")

        if not redirect_uri:
            raise ValueError("Meta redirect URI is missing")

        params = {
            "client_id": settings.META_APP_ID,
            "config_id": config_id,
            "display": "popup",
            "override_default_response_type": "true",
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
            "prompt": "login",
        }

        return (
            "https://www.facebook.com/dialog/oauth?"
            + urlencode(params)
        )

    # --------------------------------------------------
    # Existing SocialFlow login — preserved
    # --------------------------------------------------

    def get_login_url(self, state: str) -> str:

        return self._build_login_url(
            state=state,
            config_id=settings.META_CONFIG_ID,
            redirect_uri=settings.META_REDIRECT_URI,
        )

    # --------------------------------------------------
    # New CRM Lite login — separate configuration
    # --------------------------------------------------

    def get_crm_lite_login_url(self, state: str) -> str:

        return self._build_login_url(
            state=state,
            config_id=self.CRM_LITE_CONFIG_ID,
            redirect_uri=self.CRM_LITE_REDIRECT_URI,
        )

    # --------------------------------------------------
    # Shared Meta authorization-code exchange
    # --------------------------------------------------

    async def _exchange_code(
        self,
        code: str,
        redirect_uri: str,
    ) -> dict:

        if not settings.META_APP_ID:
            raise ValueError("META_APP_ID is missing")

        if not settings.META_APP_SECRET:
            raise ValueError("META_APP_SECRET is missing")

        if not settings.META_GRAPH_API_VERSION:
            raise ValueError("META_GRAPH_API_VERSION is missing")

        url = (
            f"https://graph.facebook.com/"
            f"{settings.META_GRAPH_API_VERSION}/oauth/access_token"
        )

        params = {
            "client_id": settings.META_APP_ID,
            "client_secret": settings.META_APP_SECRET,
            "redirect_uri": redirect_uri,
            "code": code,
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()

        if "access_token" not in data:
            raise ValueError("Meta did not return an access token")

        return data

    # Existing SocialFlow token exchange.
    async def exchange_code(self, code: str) -> dict:

        return await self._exchange_code(
            code=code,
            redirect_uri=settings.META_REDIRECT_URI,
        )

    # New CRM Lite token exchange.
    async def exchange_crm_lite_code(self, code: str) -> dict:

        return await self._exchange_code(
            code=code,
            redirect_uri=self.CRM_LITE_REDIRECT_URI,
        )


meta_oauth_service = MetaOAuthService()
