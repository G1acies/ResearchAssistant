from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

ProviderProtocol = Literal["anthropic", "openai_compatible"]


class ProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    protocol: ProviderProtocol
    base_url: str = Field(min_length=1, max_length=500)
    api_key: str = Field(min_length=1, max_length=4000)
    model: str = Field(min_length=1, max_length=200)
    is_default: bool = False
    capabilities: dict[str, Any] = Field(default_factory=dict)

    @field_validator("protocol", mode="before")
    @classmethod
    def normalize_protocol(cls, value: object) -> object:
        if isinstance(value, str):
            return value.replace("-", "_")
        return value

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("base_url 必须以 http:// 或 https:// 开头")
        return cleaned

    @field_validator("name", "model")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("字段不能为空")
        return cleaned


class ProviderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    protocol: ProviderProtocol | None = None
    base_url: str | None = Field(default=None, min_length=1, max_length=500)
    api_key: str | None = Field(default=None, max_length=4000)
    model: str | None = Field(default=None, min_length=1, max_length=200)
    is_default: bool | None = None
    capabilities: dict[str, Any] | None = None

    @field_validator("protocol", mode="before")
    @classmethod
    def normalize_protocol(cls, value: object) -> object:
        if isinstance(value, str):
            return value.replace("-", "_")
        return value

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("base_url 必须以 http:// 或 https:// 开头")
        return cleaned

    @field_validator("name", "model")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("字段不能为空")
        return cleaned


class ProviderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    protocol: str
    base_url: str
    model: str
    is_default: bool
    capabilities: dict[str, Any]
    api_key_masked: str
    created_at: datetime
    updated_at: datetime


class ProviderTestOut(BaseModel):
    ok: bool
    protocol: str
    model: str
    latency_ms: int
    response_preview: str = ""
    message: str = ""


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    provider_config_id: UUID | None = None
    workspace_id: UUID | None = None
    model_id: str | None = Field(default=None, max_length=200)
    use_rag: bool = True


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    provider_config_id: UUID | None = None
    workspace_id: UUID | None = None
    model_id: str | None = Field(default=None, max_length=200)
    archived: bool | None = None
    pinned: bool | None = None
    use_rag: bool | None = None


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    message_count: int = 0
    provider_config_id: UUID | None
    workspace_id: UUID | None
    model_id: str | None
    archived: bool
    pinned: bool
    use_rag: bool
    model_confirmed: bool
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: str
    content: str
    status: str
    model_id: str | None
    usage: dict[str, Any] | None
    error: str | None
    citations: list[dict[str, Any]] | None
    created_at: datetime


class ConversationDetail(ConversationSummary):
    messages: list[MessageOut] = Field(default_factory=list)


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=100_000)
    provider_config_id: UUID | None = None
    model_id: str | None = Field(default=None, max_length=200)

    @field_validator("content")
    @classmethod
    def strip_content(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("消息不能为空")
        return cleaned


class SendMessageResponse(BaseModel):
    run_id: UUID
    user_message: MessageOut
    assistant_message: MessageOut


class MessageDeleteResponse(BaseModel):
    deleted_message_ids: list[UUID]


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    user_message_id: UUID | None
    assistant_message_id: UUID | None
    status: str
    model_id: str | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class PaperOut(BaseModel):
    id: UUID
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None
    venue: str | None
    doi: str | None
    arxiv_id: str | None
    abstract: str | None
    status: str
    page_count: int | None
    parse_error: str | None
    parsed_at: datetime | None
    parse_warnings: list[str] = Field(default_factory=list)
    index_error: str | None
    indexed_at: datetime | None
    chunk_count: int | None
    file_id: UUID | None
    file_size: int
    original_name: str
    created_at: datetime
    updated_at: datetime


class PaperUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    authors: list[str] | None = None
    year: int | None = Field(default=None, ge=0, le=3000)
    venue: str | None = Field(default=None, max_length=300)
    doi: str | None = Field(default=None, max_length=200)
    arxiv_id: str | None = Field(default=None, max_length=100)
    abstract: str | None = Field(default=None, max_length=100_000)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("标题不能为空")
        return cleaned

    @field_validator("authors")
    @classmethod
    def normalize_authors(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        authors = [author.strip() for author in value if author.strip()]
        return authors[:100]


class EmbeddingConfigCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    protocol: Literal["openai_compatible"] = "openai_compatible"
    base_url: str = Field(min_length=1, max_length=500)
    api_key: str = Field(min_length=1, max_length=4000)
    model: str = Field(min_length=1, max_length=200)
    batch_size: int = Field(default=10, ge=1, le=2048)
    is_default: bool = False

    @field_validator("name", "model")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("字段不能为空")
        return cleaned

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("base_url 必须以 http:// 或 https:// 开头")
        return cleaned


class EmbeddingConfigUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    base_url: str | None = Field(default=None, min_length=1, max_length=500)
    api_key: str | None = Field(default=None, max_length=4000)
    model: str | None = Field(default=None, min_length=1, max_length=200)
    batch_size: int | None = Field(default=None, ge=1, le=2048)
    is_default: bool | None = None

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("base_url 必须以 http:// 或 https:// 开头")
        return cleaned


class EmbeddingConfigOut(BaseModel):
    id: UUID
    name: str
    protocol: str
    base_url: str
    model: str
    dimensions: int
    batch_size: int
    is_default: bool
    api_key_masked: str
    created_at: datetime
    updated_at: datetime


class EmbeddingTestOut(BaseModel):
    ok: bool
    model: str
    dimensions: int
    latency_ms: int
    message: str = ""


class RunLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: UUID
    conversation_id: UUID
    stage: str
    event: str
    level: str
    message: str
    payload: dict[str, Any]
    duration_ms: int | None
    created_at: datetime


class WorkspaceFileOut(BaseModel):
    path: str
    size: int
    modified_at: float


class WorkspaceFileContentOut(WorkspaceFileOut):
    content: str


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("工作区名称不能为空")
        return cleaned


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("工作区名称不能为空")
        return cleaned


class WorkspaceOut(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    is_default: bool
    conversation_count: int = 0
    root: str
    display_path: str
    created_at: datetime
    updated_at: datetime


class WorkspaceFileWriteIn(BaseModel):
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(max_length=2_000_000)
    workspace_id: UUID | None = None


class WorkspaceRunIn(BaseModel):
    command: str = Field(min_length=1, max_length=4000)
    timeout_seconds: int | None = Field(default=None, ge=1, le=600)
    workspace_id: UUID | None = None


class ToolApprovalIn(BaseModel):
    approved: bool


class WorkspaceRunOut(BaseModel):
    command: str
    cwd: str
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool
    truncated: bool


class DatasetEntryOut(BaseModel):
    name: str
    path: str
    is_dir: bool
    size: int
    file_count: int
    truncated: bool


class DatasetInfoOut(BaseModel):
    root: str
    exists: bool
    entries: list[DatasetEntryOut]


class HealthOut(BaseModel):
    status: str
    database: str
    version: str
    project: str | None = None
