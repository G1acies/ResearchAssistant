from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Local repo root. In the Docker image this resolves to "/", so the default
# data directory becomes "/data", which matches the compose volume.
REPO_ROOT = Path(__file__).resolve().parents[3]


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
    data_dir: Path = REPO_ROOT / "data"
    secret_key: str | None = None
    # Shared, read-only convention for datasets. Defaults to data/dataset.
    dataset_dir: Path | None = None

    @field_validator("data_dir", mode="after")
    @classmethod
    def resolve_data_dir(cls, value: Path) -> Path:
        path = value.expanduser()
        if not path.is_absolute():
            path = REPO_ROOT / path
        return path.resolve()

    @field_validator("dataset_dir", mode="after")
    @classmethod
    def resolve_dataset_dir(cls, value: Path | None) -> Path | None:
        if value is None:
            return None
        path = value.expanduser()
        if not path.is_absolute():
            path = REPO_ROOT / path
        return path.resolve()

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

    agent_tools_enabled: bool = True
    agent_max_steps: int = 8
    agent_tool_approval_timeout_seconds: int = 600
    agent_tool_system_note: str = (
        "你可以使用工作区工具读写项目代码。只在需要查看或修改项目代码时调用工具，"
        "普通问答不要调用。读取文件优先使用 read_file，"
        "修改现有文件优先使用 edit_file，只有新建或整体重写时才使用 write_file。"
        "工具路径必须相对于项目工作区；不要访问工作区外的文件。"
        "写入工具会先请求用户确认；用户拒绝时不要重复尝试，改为说明原因。"
        "不要编造工具结果，只有实际调用工具后才能声称读取或修改了文件。"
    )

    max_pdf_size_mb: int = 100
    upload_chunk_size: int = 1024 * 1024
    parse_max_pages: int = 100
    parse_timeout_seconds: int = 60
    parse_concurrency: int = 5
    parse_poll_interval_seconds: float = 0.5
    parse_use_layout: bool = True
    auto_index_after_parse: bool = True

    chunk_child_tokens: int = 400
    chunk_parent_tokens: int = 1200
    chunk_overlap_tokens: int = 60

    embedding_timeout_seconds: float = 60.0
    embedding_max_retries: int = 3

    # Phase 3 preview: a local code workspace. Commands execute as the API
    # process user; this is NOT a sandbox. The Docker runner will replace it.
    workspace_max_file_bytes: int = 1_000_000
    workspace_max_files: int = 2000
    workspace_output_max_chars: int = 100_000
    workspace_run_timeout_seconds: int = 60
    workspace_max_timeout_seconds: int = 600

    rag_top_k: int = 50
    rag_min_chunk_tokens: int = 80
    rag_context_chunks: int = 8
    rag_context_tokens: int = 8000
    rag_rrf_k: int = 60
    rag_system_prompt: str = (
        "你是 ResearchAssistant 的研究助手。下面会给出从用户论文库检索到的证据片段。"
        "只能基于这些片段回答研究问题；每个关键结论后必须用 [1]、[2] 这样的编号标注来源。"
        "如果片段不足以回答，明确说明论文库中没有找到直接依据，禁止编造引用或论文内容。"
        "区分论文原文观点与你的推断，推断部分要明确标注。回答使用中文，除非用户要求其他语言。"
    )
    rag_no_hits_note: str = (
        "本次检索没有找到相关论文片段。如果问题需要论文证据，请明确说明论文库中没有找到依据，"
        "不要编造引用；可以给出一般性说明，但必须标注这不是来自论文库的内容。"
    )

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
