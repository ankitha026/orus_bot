from functools import lru_cache
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Orus Studio Chatbot"
    APP_VERSION: str = "1.0.0"

    ENVIRONMENT: str = "development"

    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "postgresql+asyncpg://orus_user:orus_pass@localhost:5432/orus_chatbot"

    SECRET_KEY: str

    CORS_ORIGINS: List[str] = ["http://localhost:3000"]

    RATE_LIMIT_PER_MINUTE: int = Field(default=60, ge=1, le=1000)

    SESSION_TTL_HOURS: int = Field(default=24, ge=1)
    VISITOR_COOKIE_TTL_DAYS: int = Field(default=30, ge=1)

    INACTIVITY_TIMEOUT_SECONDS: int = Field(default=30, ge=5)

    MAX_MESSAGE_LENGTH: int = Field(default=2000, ge=100)

    ANALYTICS_ENABLED: bool = True

    FLOW_CONFIG_PATH: str = "data/conversation_flow.json"
    TRUST_SIGNALS_PATH: str = "data/trust_signals.json"

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True
    )


@lru_cache
def get_settings():
    return Settings()


settings = get_settings()