from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass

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
class StreamChunk:
    text: str = ""
    input_tokens: int | None = None
    output_tokens: int | None = None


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
        messages: list[dict[str, str]],
        *,
        system: str | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[StreamChunk]:
        """Yield text deltas and optional usage updates."""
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
    retryable = status_code in (408, 409, 429, 500, 502, 503, 504)
    return ProviderError(
        f"{provider_name} 请求失败（HTTP {status_code}）：{excerpt or '无响应内容'}",
        code="provider_http_error",
        status_code=502,
        retryable=retryable,
    )
