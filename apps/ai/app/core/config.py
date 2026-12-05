import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"

    # LLM providers
    nvidia_api_key: str = os.getenv("NVIDIA_API_KEY")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY")
    kilo_api_key: str = os.getenv("KILO_API_KEY")
    kilo_base_url: str = "https://ai-gateway.kilo.ai/api/v1"

    # Databases
    postgres_url: str = "postgresql+psycopg://taxlens:taxlens@localhost:5432/taxlens"
    redis_url: str = "redis://localhost:6379/0"
    chroma_host: str = "localhost"
    chroma_port: int = 8001

    # Config paths
    models_config_path: Path = Path("config/models.yaml")

    @property
    def is_dev(self) -> bool:
        """Return True when running in development mode."""
        return self.app_env.lower() in {"dev", "development", "local"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
