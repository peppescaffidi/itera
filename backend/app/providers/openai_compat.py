import json
from typing import Any

import httpx

from app.providers.base import (
    AIProviderError,
    ChatMessage,
    LLMResponse,
    TokenUsage,
    ToolCall,
    ToolDefinition,
)

PROVIDER_DEFAULT_BASE_URLS: dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://host.docker.internal:11434/v1",
}


def _serialize_openai_message(m: ChatMessage) -> dict[str, Any]:
    if m.role == "tool":
        msg: dict[str, Any] = {
            "role": "tool",
            "content": m.content,
            "tool_call_id": m.tool_call_id or "",
        }
        if m.name:
            msg["name"] = m.name
        return msg
    if m.role == "assistant" and m.tool_calls:
        return {
            "role": "assistant",
            "content": m.content if m.content else None,
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                    },
                }
                for tc in m.tool_calls
            ],
        }
    return {"role": m.role, "content": m.content}


def _parse_tool_arguments(raw_args: Any) -> dict[str, Any]:
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str) and raw_args.strip():
        try:
            parsed = json.loads(raw_args)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return {}
    return {}


class OpenAICompatibleProvider:
    """Adapter for OpenAI, OpenRouter, Ollama, and custom OpenAI-compatible endpoints."""

    def __init__(
        self,
        *,
        provider: str,
        model: str,
        base_url: str | None = None,
        api_key: str = "",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.provider = provider
        self.model = model
        resolved_url = (
            (base_url or PROVIDER_DEFAULT_BASE_URLS.get(provider, "")).strip().rstrip("/")
        )
        if not resolved_url:
            raise AIProviderError(
                f"Base URL mancante per il provider '{provider}'.", status_code=400
            )
        self.base_url = resolved_url
        self.api_key = api_key.strip()
        self._client = client

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if self.provider == "openrouter":
            headers["HTTP-Referer"] = "http://localhost:3000"
            headers["X-Title"] = "Personal GTD"
        return headers

    async def generate(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.3,
        json_mode: bool = False,
        tools: list[ToolDefinition] | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        if not self.api_key and self.provider in {"openai", "openrouter"}:
            raise AIProviderError(
                f"API key mancante per '{self.provider}'. Configurala nelle Impostazioni.",
                status_code=400,
            )

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [_serialize_openai_message(m) for m in messages],
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in tools
            ]
        elif json_mode and self.provider in {"openai", "openrouter"}:
            payload["response_format"] = {"type": "json_object"}

        owns_client = self._client is None
        http = self._client or httpx.AsyncClient(timeout=45.0)
        try:
            resp = await http.post(
                f"{self.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Errore di connessione verso {self.provider}: {exc}") from exc
        finally:
            if owns_client:
                await http.aclose()

        if resp.status_code >= 400:
            raise AIProviderError(f"Errore {self.provider} ({resp.status_code}): {resp.text[:300]}")

        data = resp.json()
        try:
            message = data["choices"][0]["message"]
            content = str(message.get("content") or "")
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError(f"Risposta non valida da {self.provider}.") from exc

        parsed_tool_calls: list[ToolCall] = []
        raw_tcs = message.get("tool_calls") or []
        if isinstance(raw_tcs, list):
            for idx, tc in enumerate(raw_tcs):
                if not isinstance(tc, dict):
                    continue
                fn = tc.get("function") or {}
                name = str(fn.get("name") or "")
                if not name:
                    continue
                parsed_tool_calls.append(
                    ToolCall(
                        id=str(tc.get("id") or f"call_{idx}"),
                        name=name,
                        arguments=_parse_tool_arguments(fn.get("arguments")),
                    )
                )

        usage_obj: TokenUsage | None = None
        raw_usage = data.get("usage")
        if isinstance(raw_usage, dict):
            in_tok = int(raw_usage.get("prompt_tokens") or 0)
            out_tok = int(raw_usage.get("completion_tokens") or 0)
            tot_tok = int(raw_usage.get("total_tokens") or (in_tok + out_tok))
            usage_obj = TokenUsage(
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
            )

        return LLMResponse(
            content=content,
            provider=self.provider,
            model=self.model,
            tool_calls=tuple(parsed_tool_calls),
            usage=usage_obj,
        )

    async def healthcheck(self) -> tuple[bool, str]:
        if self.provider in {"openai", "openrouter"} and not self.api_key:
            return False, f"API key mancante per '{self.provider}'."

        owns_client = self._client is None
        http = self._client or httpx.AsyncClient(timeout=10.0)
        try:
            resp = await http.get(f"{self.base_url}/models", headers=self._headers())
            if resp.status_code < 400:
                return True, f"Connessione a {self.provider} ({self.model}) riuscita."
            return False, f"HTTP {resp.status_code}: {resp.text[:200]}"
        except httpx.HTTPError as exc:
            return False, f"Impossibile raggiungere {self.base_url}: {exc}"
        finally:
            if owns_client:
                await http.aclose()
