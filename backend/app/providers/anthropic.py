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

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"


def _serialize_anthropic_messages(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    conv: list[dict[str, Any]] = []
    for m in messages:
        if m.role == "system":
            continue
        if m.role == "assistant" and m.tool_calls:
            blocks: list[dict[str, Any]] = []
            if m.content:
                blocks.append({"type": "text", "text": m.content})
            for tc in m.tool_calls:
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": tc.id,
                        "name": tc.name,
                        "input": tc.arguments,
                    }
                )
            conv.append({"role": "assistant", "content": blocks})
        elif m.role == "tool":
            block = {
                "type": "tool_result",
                "tool_use_id": m.tool_call_id or "",
                "content": m.content,
            }
            # Merge consecutive tool_result blocks into a single user turn
            if conv and conv[-1]["role"] == "user" and isinstance(conv[-1]["content"], list):
                conv[-1]["content"].append(block)
            else:
                conv.append({"role": "user", "content": [block]})
        else:
            conv.append({"role": m.role, "content": m.content})
    return conv


class AnthropicProvider:
    """Native Anthropic Messages REST API adapter."""

    provider = "anthropic"

    def __init__(
        self,
        *,
        model: str,
        api_key: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.model = model
        self.api_key = api_key.strip()
        self._client = client

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

    async def generate(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.3,
        json_mode: bool = False,
        tools: list[ToolDefinition] | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        if not self.api_key:
            raise AIProviderError(
                "API key mancante per Anthropic. Configurala nelle Impostazioni.", status_code=400
            )

        system_parts = [m.content for m in messages if m.role == "system" and m.content]
        if json_mode and not tools:
            system_parts.append(
                "Rispondi esclusivamente con un oggetto JSON valido, "
                "senza testo aggiuntivo o markdown."
            )

        conv = _serialize_anthropic_messages(messages)
        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens if max_tokens is not None else 1536,
            "temperature": temperature,
            "messages": conv,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        if tools:
            payload["tools"] = [
                {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": t.parameters,
                }
                for t in tools
            ]

        owns_client = self._client is None
        http = self._client or httpx.AsyncClient(timeout=45.0)
        try:
            resp = await http.post(ANTHROPIC_API_URL, headers=self._headers(), json=payload)
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Errore di connessione verso Anthropic: {exc}") from exc
        finally:
            if owns_client:
                await http.aclose()

        if resp.status_code >= 400:
            raise AIProviderError(f"Errore Anthropic ({resp.status_code}): {resp.text[:300]}")

        data = resp.json()
        try:
            raw_blocks = data["content"]
            content = "".join(
                block["text"] for block in raw_blocks if block.get("type") == "text"
            )
        except (KeyError, TypeError) as exc:
            raise AIProviderError("Risposta non valida da Anthropic.") from exc

        parsed_tool_calls: list[ToolCall] = []
        for idx, block in enumerate(raw_blocks):
            if isinstance(block, dict) and block.get("type") == "tool_use":
                name = str(block.get("name") or "")
                if not name:
                    continue
                inp = block.get("input")
                parsed_tool_calls.append(
                    ToolCall(
                        id=str(block.get("id") or f"toolu_{idx}"),
                        name=name,
                        arguments=inp if isinstance(inp, dict) else {},
                    )
                )

        usage_obj: TokenUsage | None = None
        raw_usage = data.get("usage")
        if isinstance(raw_usage, dict):
            in_tok = int(raw_usage.get("input_tokens") or 0)
            out_tok = int(raw_usage.get("output_tokens") or 0)
            usage_obj = TokenUsage(
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=in_tok + out_tok,
            )

        return LLMResponse(
            content=content,
            provider=self.provider,
            model=self.model,
            tool_calls=tuple(parsed_tool_calls),
            usage=usage_obj,
        )

    async def healthcheck(self) -> tuple[bool, str]:
        if not self.api_key:
            return False, "API key mancante per Anthropic."

        payload = {
            "model": self.model,
            "max_tokens": 1,
            "messages": [{"role": "user", "content": "ping"}],
        }
        owns_client = self._client is None
        http = self._client or httpx.AsyncClient(timeout=10.0)
        try:
            resp = await http.post(ANTHROPIC_API_URL, headers=self._headers(), json=payload)
            if resp.status_code < 400:
                return True, f"Connessione ad Anthropic ({self.model}) riuscita."
            return False, f"HTTP {resp.status_code}: {resp.text[:200]}"
        except httpx.HTTPError as exc:
            return False, f"Impossibile raggiungere Anthropic: {exc}"
        finally:
            if owns_client:
                await http.aclose()
