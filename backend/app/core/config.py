from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from environment variables / `.env`."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "how-i-spend API"
    environment: str = "local"
    cors_origins: list[str] = ["http://localhost:5173"]
    # 12-factor config: connection details come from the environment, never hardcoded.
    database_url: str = "postgresql+asyncpg://howispend:howispend@localhost:5432/howispend"
    # Single-user password gate (HTTP Basic). Empty = no gate, for local development only.
    app_password: str = ""
    # Built frontend to serve from the same origin as the API; unset/missing = API only.
    static_dir: str = "static"
    # AI expense parsing (Google Gemini free tier). Empty key = the parse endpoint answers 503.
    gemini_api_key: str = ""
    # Configurable: model names change over time, so switching is an env var, not a deploy of code.
    gemini_model: str = "gemini-2.5-flash"
    # Below this self-reported confidence the parse is rejected and no drafts are offered.
    parse_min_confidence: float = 0.5
    # Stand-in identity until real auth exists: every request acts as this (seeded) user.
    demo_user_email: str = "demo@example.com"

    @field_validator("database_url")
    @classmethod
    def _use_asyncpg(cls, url: str) -> str:
        # Adapter pattern: hosts like Neon hand out `postgresql://...?sslmode=require`; asyncpg
        # needs its own driver prefix and spells the SSL option `ssl`.
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+asyncpg://" + url.removeprefix(prefix)
        return url.replace("sslmode=", "ssl=").replace("&channel_binding=require", "")


@lru_cache
def get_settings() -> Settings:
    return Settings()
