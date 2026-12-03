
import json
import os
from pathlib import Path

from app.core.config import settings


class TokenStore:

    def __init__(self):
        self.token_file = Path(".private/instagram_credentials.json")

    def save_credentials(
        self,
        access_token: str,
        account_id: str | None = None
    ):
        """Save Instagram credentials locally for development."""

        self.token_file.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        credentials = {
            "access_token": access_token,
            "account_id": account_id
        }

        with self.token_file.open("w", encoding="utf-8") as file:
            json.dump(credentials, file)

        # Restrict file permissions where supported.
        try:
            os.chmod(self.token_file, 0o600)
        except OSError:
            pass

    def load_credentials(self) -> dict:
        """Load locally stored Instagram credentials."""

        if not self.token_file.exists():
            return {}

        with self.token_file.open("r", encoding="utf-8") as file:
            return json.load(file)

    def is_configured(self) -> bool:
        credentials = self.load_credentials()

        return bool(
            credentials.get("access_token")
            or settings.INSTAGRAM_ACCESS_TOKEN
        )


token_store = TokenStore()
