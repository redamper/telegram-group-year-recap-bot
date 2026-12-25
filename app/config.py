"""Configuration management backed by environment variables and .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

# Load .env if present
load_dotenv(ENV_FILE)


@dataclass
class Settings:
    telegram_bot_token: str
    llm_base_url: str
    llm_model: str
    llm_api_key: str
    llm_temperature: float
    llm_num_ctx: int
    app_host: str
    app_port: int
    database_path: Path


def get_settings() -> Settings:
    """Read current settings from environment."""
    db_raw = os.getenv("DATABASE_PATH", "data/recap.db")
    db_path = Path(db_raw)
    if not db_path.is_absolute():
        db_path = PROJECT_ROOT / db_path

    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        llm_base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434").strip().rstrip("/"),
        llm_model=os.getenv("LLM_MODEL", "qwen2.5:14b").strip(),
        llm_api_key=os.getenv("LLM_API_KEY", "ollama").strip(),
        llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0.8")),
        llm_num_ctx=int(os.getenv("LLM_NUM_CTX", "16384")),
        app_host=os.getenv("APP_HOST", "127.0.0.1").strip(),
        app_port=int(os.getenv("APP_PORT", "8000")),
        database_path=db_path,
    )
