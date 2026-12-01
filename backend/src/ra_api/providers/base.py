import json
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx

from ra_api.config import get_settings


class ProviderError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        code: str = "provider_error",
        status_code: int = 502,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.retryable = retryable


@dataclass(slots=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(slots=True)
class ToolSchema:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(slots=True)
class StreamChunk:
    text: str = ""
    input_tokens: int | None = None
    output_tokens: int | None = None
    tool_call: ToolCall | None = None


@dataclass(slots=True)
class ProviderTestResult:
    ok: bool
    protocol: str
    model: str
    latency_ms: int
    response_preview: str
    message: str


class ChatProvider(ABC):
    protocol: str

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float | None = None,
        connect_timeout_seconds: float | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds or settings.provider_timeout_seconds
        self.connect_timeout_seconds = (
            connect_timeout_seconds or settings.provider_connect_timeout_seconds
        )

    def _timeout(self) -> httpx.Timeout:
        return httpx.Timeout(
            connect=self.connect_timeout_seconds,
            read=self.timeout_seconds,
            write=30.0,
            pool=self.connect_timeout_seconds,
        )

    @abstractmethod
    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        system: str | None = None,
        max_tokens: int | None = None,
        tools: list[ToolSchema] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Yield text deltas, usage updates, and completed tool calls."""
        raise NotImplementedError

    @abstractmethod
    def format_assistant_tool_message(
        self, text: str, tool_calls: list[ToolCall]
    ) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def format_tool_results(
        self, results: list[tuple[ToolCall, str]]
    ) -> list[dict[str, Any]]:
        raise NotImplementedError

    async def test_connection(self) -> ProviderTestResult:
        import time

        started = time.perf_counter()
        preview = ""
        try:
            async for chunk in self.stream_chat(
                [{"role": "user", "content": "请只回复 OK"}],
                max_tokens=16,
            ):
                preview += chunk.text
                if len(preview) >= 80:
                    break
        except ProviderError as exc:
            return ProviderTestResult(
                ok=False,
                protocol=self.protocol,
                model=self.model,
                latency_ms=int((time.perf_counter() - started) * 1000),
                response_preview="",
                message=exc.message,
            )
        except httpx.HTTPError as exc:
            return ProviderTestResult(
                ok=False,
                protocol=self.protocol,
                model=self.model,
                latency_ms=int((time.perf_counter() - started) * 1000),
                response_preview="",
                message=f"连接失败：无法访问 Provider，请检查 Base URL 与网络（{exc}）。",
            )
        except Exception as exc:
            return ProviderTestResult(
                ok=False,
                protocol=self.protocol,
                model=self.model,
                latency_ms=int((time.perf_counter() - started) * 1000),
                response_preview="",
                message=f"连接失败：{exc}",
            )

        latency_ms = int((time.perf_counter() - started) * 1000)
        return ProviderTestResult(
            ok=True,
            protocol=self.protocol,
            model=self.model,
            latency_ms=latency_ms,
            response_preview=preview.strip()[:200],
            message="连接成功，已收到流式响应。",
        )


def endpoint(base_url: str, path: str) -> str:
    base = base_url.rstrip("/")
    if base.endswith(path):
        return base
    return f"{base}{path}"


def provider_error_from_response(
    *,
    status_code: int,
    body: str,
    provider_name: str,
) -> ProviderError:
    excerpt = body.strip().replace("\n", " ")[:500]
    message, code = _extract_error(body)
    lowered = f"{message} {excerpt}".lower()

    if code in {"insufficient_quota", "arrearage"} or any(
        token in lowered
        for token in (
            "free quota exhausted",
            "insufficient quota",
            "insufficient_quota",
            "余额不足",
            "arrearage",
        )
    ):
        return ProviderError(
            "模型额度不足或免费额度已用尽。请在服务商控制台充值、关闭"
            "“仅使用免费额度”，或在当前会话切换到其他模型。",
            code="insufficient_quota",
            status_code=402,
            retryable=False,
        )

    if status_code == 404 and "model" in lowered:
        return ProviderError(
            f"模型不存在或当前 API Key 无权访问：{message or excerpt}",
            code="model_not_found",
            status_code=404,
            retryable=False,
        )

    retryable = status_code in (408, 409, 429, 500, 502, 503, 504)
    return ProviderError(
        f"{provider_name} 请求失败（HTTP {status_code}）："
        f"{message or excerpt or '无响应内容'}",
        code=code or "provider_http_error",
        status_code=502,
        retryable=retryable,
    )


def _extract_error(body: str) -> tuple[str, str]:
    try:
        payload = json.loads(body)
    except (TypeError, ValueError):
        return "", ""
    if not isinstance(payload, dict):
        return "", ""

    error = payload.get("error")
    if isinstance(error, dict):
        message = str(error.get("message") or error.get("detail") or "")
        code = str(error.get("code") or error.get("type") or "")
        return message, code
    if isinstance(error, str):
        return error, ""

    message = payload.get("message") or payload.get("detail") or ""
    code = payload.get("code") or ""
    return str(message), str(code)
