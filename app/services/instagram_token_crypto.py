
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


class InstagramTokenCrypto:

    def __init__(self):
        self._fernet = None

    def _get_fernet(self):
        key = settings.INSTAGRAM_TOKEN_ENCRYPTION_KEY

        if not key:
            raise RuntimeError(
                "Instagram token encryption key is not configured."
            )

        try:
            return Fernet(key.encode("utf-8"))
        except (ValueError, TypeError):
            raise RuntimeError(
                "Instagram token encryption key is invalid."
            )

    def encrypt(self, access_token: str) -> str:
        if not access_token:
            raise ValueError("Access token cannot be empty.")

        fernet = self._get_fernet()

        return fernet.encrypt(
            access_token.encode("utf-8")
        ).decode("utf-8")

    def decrypt(self, encrypted_token: str) -> str:
        if not encrypted_token:
            raise ValueError("Encrypted token cannot be empty.")

        fernet = self._get_fernet()

        try:
            return fernet.decrypt(
                encrypted_token.encode("utf-8")
            ).decode("utf-8")
        except InvalidToken:
            raise ValueError(
                "Instagram access token could not be decrypted."
            )


instagram_token_crypto = InstagramTokenCrypto()
