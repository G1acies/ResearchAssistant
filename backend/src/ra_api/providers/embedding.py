import asyncio
import time
from dataclasses import dataclass
from typing import Any

import httpx

from ra_api.config import get_settings


class EmbeddingError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 502,
        retryable: bool = True,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.retryable = retryable


@dataclass(slots=True)
class EmbeddingTestResult:
    model: str
    dimensions: int
    latency_ms: int


def embedding_endpoint(base_url: str) -> str:
    url = base_url.strip().rstrip("/")
    if url.endswith("/embeddings"):
        return url
    return f"{url}/embeddings"


class OpenAICompatibleEmbeddingClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        batch_size: int = 10,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
    ) -> None:
        settings = get_settings()
        self.base_url = base_url
        self.endpoint = embedding_endpoint(base_url)
        self.api_key = api_key
        self.model = model
        self.batch_size = max(1, batch_size)
        self.timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else settings.embedding_timeout_seconds
        )
        self.max_retries = max(1, max_retries or settings.embedding_max_retries)

    async def test(self) -> EmbeddingTestResult:
        started = time.perf_counter()
        vectors = await self.embed(["ResearchAssistant embedding connection test"])
        latency_ms = int((time.perf_counter() - started) * 1000)
        return EmbeddingTestResult(
            model=self.model,
            dimensions=len(vectors[0]) if vectors else 0,
            latency_ms=latency_ms,
        )

    async def embed(self, texts: list[str]) -> list[list[float]]:
        cleaned = [text.strip() for text in texts]
        if not cleaned:
            return []
        if any(not text for text in cleaned):
            raise EmbeddingError("Embedding 输入不能为空", status_code=400, retryable=False)

        vectors: list[list[float]] = []
        for start in range(0, len(cleaned), self.batch_size):
            batch = cleaned[start : start + self.batch_size]
            vectors.extend(await self._request_batch(batch))

        dimensions = len(vectors[0]) if vectors else 0
        if dimensions == 0:
            raise EmbeddingError("Embedding API 返回了空向量")
        if any(len(vector) != dimensions for vector in vectors):
            raise EmbeddingError("Embedding API 返回的向量维度不一致")
        return vectors

    async def _request_batch(self, batch: list[str]) -> list[list[float]]:
        payload: dict[str, Any] = {"model": self.model, "input": batch}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.post(
                        self.endpoint,
                        json=payload,
                        headers=headers,
                    )
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt + 1 < self.max_retries:
                    await asyncio.sleep(2**attempt)
                    continue
                raise EmbeddingError(
                    f"Embedding API 连接失败：{exc}"
                ) from exc

            if response.status_code in {429, 500, 502, 503, 504} and (
                attempt + 1 < self.max_retries
            ):
                await asyncio.sleep(2**attempt)
                continue

            if response.status_code >= 400:
                raise EmbeddingError(
                    f"Embedding API 请求失败（HTTP {response.status_code}）："
                    f"{_error_detail(response)}",
                    status_code=400 if response.status_code < 500 else 502,
                    retryable=response.status_code >= 500 or response.status_code == 429,
                )

            try:
                body = response.json()
            except ValueError as exc:
                raise EmbeddingError("Embedding API 返回了非 JSON 响应") from exc

            data = body.get("data")
            if not isinstance(data, list) or len(data) != len(batch):
                raise EmbeddingError("Embedding API 返回的数据数量不匹配")

            ordered = sorted(
                data,
                key=lambda item: item.get("index", 0) if isinstance(item, dict) else 0,
            )
            vectors: list[list[float]] = []
            for item in ordered:
                if not isinstance(item, dict) or not isinstance(item.get("embedding"), list):
                    raise EmbeddingError("Embedding API 返回的向量格式不正确")
                try:
                    vector = [float(value) for value in item["embedding"]]
                except (TypeError, ValueError) as exc:
                    raise EmbeddingError("Embedding API 返回了非数值向量") from exc
                if not vector:
                    raise EmbeddingError("Embedding API 返回了空向量")
                vectors.append(vector)
            return vectors

        if isinstance(last_error, Exception):
            raise EmbeddingError(f"Embedding API 请求失败：{last_error}")
        raise EmbeddingError("Embedding API 请求失败")


def _error_detail(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:500] or "未知错误"
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and error.get("message"):
            return str(error["message"])[:500]
        if isinstance(error, str):
            return error[:500]
        detail = body.get("detail")
        if isinstance(detail, str):
            return detail[:500]
    return response.text[:500] or "未知错误"
