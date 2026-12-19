import os
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

# Base directory for the project
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # Server settings
    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = 8000
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"

    # Database
    DATABASE_URL: str = f"sqlite:///{PROJECT_ROOT}/data/jobs.db"

    # Directory Paths
    PROJECT_ROOT_PATH: Path = PROJECT_ROOT
    DATA_DIR: Path = PROJECT_ROOT / "data"
    EXPORTS_DIR: Path = PROJECT_ROOT / "exports"
    LOGS_DIR: Path = PROJECT_ROOT / "logs"
    CONFIG_DIR: Path = PROJECT_ROOT / "config"
    EXCEL_EXPORT_PATH: Path = PROJECT_ROOT / "exports" / "job_tracker.xlsx"

    # Search defaults
    DEFAULT_SEARCH_HOURS_OLD: int = 168
    DEFAULT_RESULTS_WANTED: int = 25
    MAX_SEARCH_RESULTS_PER_SOURCE: int = 50
    REQUEST_TIMEOUT_SECONDS: int = 15
    USER_AGENT: str = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    )

    # OpenClaw Integration
    OPENCLAW_GATEWAY_URL: str = "http://127.0.0.1:18789"
    OPENCLAW_TOKEN: str = ""  # set in .env; never hardcode credentials here
    OPENCLAW_AGENT_ID: str = "job-discovery"

    # Local LLM / Ollama
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434/v1"
    OLLAMA_MODEL: str = "qwen2.5:7b"

    def ensure_directories(self) -> None:
        """Create necessary directories if they don't already exist."""
        for d in [self.DATA_DIR, self.EXPORTS_DIR, self.LOGS_DIR, self.CONFIG_DIR]:
            d.mkdir(parents=True, exist_ok=True)

settings = Settings()
settings.ensure_directories()
