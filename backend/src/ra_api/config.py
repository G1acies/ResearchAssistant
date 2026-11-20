from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="RA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ResearchAssistant API"
    app_version: str = "0.1.0"
    api_prefix: str = "/api"

    database_url: str = "postgresql+asyncpg://ra:ra@127.0.0.1:5432/research_assistant"
    data_dir: Path = Path("./data")
    secret_key: str | None = None

    cors_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]

    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"
    auto_create_tables: bool = False

    default_project_name: str = "默认研究项目"
    max_history_messages: int = 60
    chat_max_tokens: int = 4096
    provider_timeout_seconds: float = 300.0
    provider_connect_timeout_seconds: float = 10.0

    max_pdf_size_mb: int = 100
    upload_chunk_size: int = 1024 * 1024
    parse_max_pages: int = 100
    parse_timeout_seconds: int = 60
    parse_concurrency: int = 5
    parse_poll_interval_seconds: float = 0.5
    parse_use_layout: bool = True

    anthropic_version: str = "2023-06-01"
    system_prompt: str = (
        "你是 ResearchAssistant 的研究助手，擅长论文阅读、研究规划与实验设计。"
        "当前版本是阶段一，只支持普通多轮对话，尚未接入论文库与工具调用。"
        "回答要严谨、简洁，区分事实与推断；不确定时明确说明。"
        "不要声称已经阅读了用户未提供的论文或数据。"
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
