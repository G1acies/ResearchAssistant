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
    model_id: str | None = Field(default=None, max_length=200)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    provider_config_id: UUID | None = None
    model_id: str | None = Field(default=None, max_length=200)
    archived: bool | None = None
    pinned: bool | None = None


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    message_count: int = 0
    provider_config_id: UUID | None
    model_id: str | None
    archived: bool
    pinned: bool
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


class HealthOut(BaseModel):
    status: str
    database: str
    version: str
    project: str | None = None
