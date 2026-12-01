from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    loki_url: str = "http://loki.monitoring.svc.cluster.local:3100"
    prometheus_url: str = "http://prometheus-operated.monitoring.svc.cluster.local:9090"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    tool_timeout_seconds: float = 8.0
    max_agent_steps: int = 6
    cors_origins_raw: str = Field(
        default="http://localhost:3000",
        validation_alias="CORS_ORIGINS",
    )

    @property
    def cors_origins(self) -> list[str]:
        return [item.strip() for item in self.cors_origins_raw.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
