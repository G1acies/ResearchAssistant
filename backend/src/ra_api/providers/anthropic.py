import json
from collections.abc import AsyncIterator

import httpx

from ra_api.config import get_settings
from ra_api.providers.base import (
    ChatProvider,
    ProviderError,
    StreamChunk,
    provider_error_from_response,
)


class AnthropicProvider(ChatProvider):
    protocol = "anthropic"

    def _url(self) -> str:
        base = self.base_url
        if base.endswith("/messages"):
            return base
        if base.endswith("/v1"):
            return f"{base}/messages"
        return f"{base}/v1/messages"

    async def stream_chat(
        self,
        messages: list[dict[str, str]],
        *,
        system: str | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[StreamChunk]:
        settings = get_settings()
        payload: dict[str, object] = {
            "model": self.model,
            "max_tokens": max_tokens or settings.chat_max_tokens,
            "stream": True,
            "messages": messages,
        }
        if system:
            payload["system"] = system

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": settings.anthropic_version,
            "content-type": "application/json",
            "accept": "text/event-stream",
        }

        async with httpx.AsyncClient(timeout=self._timeout()) as client:
            async with client.stream(
                "POST", self._url(), headers=headers, json=payload
            ) as response:
                if response.status_code >= 400:
                    body = (await response.aread()).decode("utf-8", errors="replace")
                    raise provider_error_from_response(
                        status_code=response.status_code,
                        body=body,
                        provider_name="Anthropic",
                    )

                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw:
                        continue
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        continue

                    event_type = event.get("type")
                    if event_type == "message_start":
                        usage = event.get("message", {}).get("usage", {})
                        input_tokens = usage.get("input_tokens")
                        if input_tokens is not None:
                            yield StreamChunk(input_tokens=int(input_tokens))
                    elif event_type == "content_block_delta":
                        text = event.get("delta", {}).get("text", "")
                        if text:
                            yield StreamChunk(text=text)
                    elif event_type == "message_delta":
                        usage = event.get("usage", {})
                        output_tokens = usage.get("output_tokens")
                        if output_tokens is not None:
                            yield StreamChunk(output_tokens=int(output_tokens))
                    elif event_type == "message_stop":
                        break
                    elif event_type == "error":
                        error = event.get("error", {})
                        raise ProviderError(
                            f"Anthropic 返回错误：{error.get('message', '未知错误')}",
                            code=f"anthropic_{error.get('type', 'error')}",
                            status_code=502,
                            retryable=True,
                        )
