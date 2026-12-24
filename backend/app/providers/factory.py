import httpx

from app.providers.anthropic import AnthropicProvider
from app.providers.base import AIProviderError, LLMProvider
from app.providers.gemini import GeminiProvider
from app.providers.mock import MockLLMProvider
from app.providers.openai_compat import OpenAICompatibleProvider


def create_llm_provider(
    *,
    provider: str,
    model: str,
    base_url: str | None = None,
    api_key: str = "",
    client: httpx.AsyncClient | None = None,
) -> LLMProvider:
    """Factory returning the configured LLMProvider adapter."""
    normalized = provider.strip().lower()
    if normalized in {"openai", "openrouter", "ollama", "custom"}:
        return OpenAICompatibleProvider(
            provider=normalized,
            model=model,
            base_url=base_url,
            api_key=api_key,
            client=client,
        )
    if normalized == "gemini":
        return GeminiProvider(model=model, api_key=api_key, client=client)
    if normalized == "anthropic":
        return AnthropicProvider(model=model, api_key=api_key, client=client)
    if normalized == "mock":
        return MockLLMProvider(model=model or "mock-1")

    raise AIProviderError(f"Provider AI non supportato: '{provider}'.", status_code=400)
