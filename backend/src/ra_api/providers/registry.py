from ra_api.providers.anthropic import AnthropicProvider
from ra_api.providers.base import ChatProvider, ProviderError
from ra_api.providers.openai import OpenAICompatibleProvider

SUPPORTED_PROTOCOLS = {"anthropic", "openai_compatible"}


def build_provider(
    *,
    protocol: str,
    base_url: str,
    api_key: str,
    model: str,
) -> ChatProvider:
    if protocol == "anthropic":
        return AnthropicProvider(base_url=base_url, api_key=api_key, model=model)
    if protocol == "openai_compatible":
        return OpenAICompatibleProvider(base_url=base_url, api_key=api_key, model=model)
    raise ProviderError(
        f"不支持的 Provider 协议：{protocol}",
        code="unsupported_protocol",
        status_code=400,
        retryable=False,
    )
