
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    # Application
    APP_NAME: str = "SocialFlow Automation"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    # Messaging Safety
    PRIVATE_REPLY_ENABLED: bool = False
    PUBLIC_COMMENT_REPLY_ENABLED: bool = False

    # Database
    DATABASE_URL: str = ""

    # Meta Application Credentials
    META_APP_ID: str = ""
    META_APP_SECRET: str = ""
    META_CONFIG_ID: str = ""

    # Meta OAuth Configuration
    META_REDIRECT_URI: str = ""
    META_GRAPH_API_VERSION: str = ""

    # Meta Webhook Configuration
    META_VERIFY_TOKEN: str = ""

    # Instagram Account
    INSTAGRAM_ACCESS_TOKEN: str = ""
    INSTAGRAM_ACCOUNT_ID: str = ""
    INSTAGRAM_TOKEN_ENCRYPTION_KEY: str = ""

    # Groq AI Configuration
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"

    # Authentication / JWT
    # CRM Lite Service Authentication
    CRM_LITE_SERVICE_SECRET: str = ""
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
