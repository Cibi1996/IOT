"""Application settings, read from environment variables (never hard-coded)."""
from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    app_env: Literal["development", "production"] = "development"
    # Where the web app is opened (used to send signed-out users to its login page)
    app_url: str = "http://localhost:5173"

    # Database
    postgres_host: str = "db"
    postgres_port: int = 5432
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr  # SecretStr hides the value in logs/reprs

    # Auth
    jwt_secret: SecretStr
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cookie_secure: bool = True
    login_max_attempts: int = 5
    lockout_minutes: int = 15
    login_rate_limit: str = "10/minute"

    # Media storage
    media_root: str = "/data/media"
    max_photo_mb: int = 10
    max_video_mb: int = 300
    video_workers: int = 2          # parallel ffmpeg jobs

    # Host header allow-list (blocks Host-header attacks)
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]

    @field_validator("jwt_secret")
    @classmethod
    def _secret_strength(cls, v: SecretStr) -> SecretStr:
        if len(v.get_secret_value()) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return v

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:"
            f"{self.postgres_password.get_secret_value()}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
