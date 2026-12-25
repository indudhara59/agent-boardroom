"""Application settings, read from environment variables or a local .env file."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_ACCESS_CODE_LENGTH = 12


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_ignore_empty=True,
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    database_url: str = "postgresql://boardroom:boardroom@localhost:5432/boardroom"

    # Comma-separated list of browser origins that may call the API.
    cors_origins: str = "http://localhost:3000"

    # Protects the free model quota. Required in production.
    access_code: SecretStr | None = None

    # Tried from left to right. Entries whose provider has no API key are skipped.
    llm_chain: str = "gemini:gemini-3.8-flash,gemini:gemini-3.5-flash-lite,groq:openai/gpt-oss-120b"
    gemini_api_key: SecretStr | None = None
    groq_api_key: SecretStr | None = None
    # Lets the team search the web. Without it, agents say that nothing was checked online.
    tavily_api_key: SecretStr | None = None

    llm_timeout_seconds: float = Field(default=30.0, gt=0)

    @property
    def cors_origin_list(self) -> list[str]:
        # Browsers send the origin without a slash at the end, but people often copy one.
        origins = (origin.strip().rstrip("/") for origin in self.cors_origins.split(","))
        return [origin for origin in origins if origin]

    @model_validator(mode="after")
    def require_access_code_in_production(self) -> Self:
        if self.environment != "production":
            return self
        code = self.access_code.get_secret_value() if self.access_code else ""
        if len(code) < MIN_ACCESS_CODE_LENGTH:
            raise ValueError(
                f"ACCESS_CODE with at least {MIN_ACCESS_CODE_LENGTH} characters "
                "is required in production"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
