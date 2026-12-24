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

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"

_GEMINI_UNSUPPORTED_SCHEMA_KEYS = {
    "additionalProperties",
    "$schema",
    "default",
    "title",
}


def _sanitize_gemini_schema(schema: Any) -> Any:
    if isinstance(schema, list):
        return [_sanitize_gemini_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    cleaned: dict[str, Any] = {}
    for k, v in schema.items():
        if k in _GEMINI_UNSUPPORTED_SCHEMA_KEYS:
            continue
        cleaned[k] = _sanitize_gemini_schema(v)
    return cleaned


def _serialize_gemini_contents(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    contents: list[dict[str, Any]] = []
    for m in messages:
        if m.role == "system":
            continue
        if m.role == "assistant":
            parts: list[dict[str, Any]] = []
            if m.content:
                parts.append({"text": m.content})
            if m.tool_calls:
                for tc in m.tool_calls:
                    parts.append({"functionCall": {"name": tc.name, "args": tc.arguments}})
            if not parts:
                parts.append({"text": ""})
            contents.append({"role": "model", "parts": parts})
        elif m.role == "tool":
            try:
                parsed = json.loads(m.content) if m.content else {}
                response_obj = parsed if isinstance(parsed, dict) else {"result": parsed}
            except json.JSONDecodeError:
                response_obj = {"result": m.content}
            contents.append(
                {
                    "role": "user",
                    "parts": [
                        {
                            "functionResponse": {
                                "name": m.name or "tool",
                                "response": response_obj,
                            }
                        }
                    ],
                }
            )
        else:
            contents.append({"role": "user", "parts": [{"text": m.content}]})
    return contents


class GeminiProvider:
    """Native Google Gemini REST API adapter."""

    provider = "gemini"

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
                "API key mancante per Gemini. Configurala nelle Impostazioni.", status_code=400
            )

        system_parts = [m.content for m in messages if m.role == "system" and m.content]
        contents = _serialize_gemini_contents(messages)

        generation_config: dict[str, Any] = {"temperature": temperature}
        if max_tokens is not None:
            generation_config["maxOutputTokens"] = max_tokens
        if json_mode and not tools:
            generation_config["responseMimeType"] = "application/json"

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": generation_config,
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        if tools:
            payload["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": t.name,
                            "description": t.description,
                            "parameters": _sanitize_gemini_schema(t.parameters),
                        }
                        for t in tools
                    ]
                }
            ]

        url = f"{GEMINI_API_BASE}/models/{self.model}:generateContent"
        owns_client = self._client is None
        http = self._client or httpx.AsyncClient(timeout=45.0)
        try:
            resp = await http.post(url, params={"key": self.api_key}, json=payload)
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Errore di connessione verso Gemini: {exc}") from exc
        finally:
            if owns_client:
                await http.aclose()

        if resp.status_code >= 400:
            raise AIProviderError(f"Errore Gemini ({resp.status_code}): {resp.text[:300]}")

        data = resp.json()
        try:
            parts = data["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIProviderError("Risposta non valida da Gemini.") from exc

        text_chunks: list[str] = []
        parsed_tool_calls: list[ToolCall] = []
        for idx, part in enumerate(parts):
            if not isinstance(part, dict):
                continue
            if "text" in part and part["text"]:
                text_chunks.append(str(part["text"]))
            if "functionCall" in part and isinstance(part["functionCall"], dict):
                fc = part["functionCall"]
                name = str(fc.get("name") or "")
                if not name:
                    continue
                args = fc.get("args")
                parsed_tool_calls.append(
                    ToolCall(
                        id=f"gemini_call_{idx}_{name}",
                        name=name,
                        arguments=args if isinstance(args, dict) else {},
                    )
                )

        usage_obj: TokenUsage | None = None
        raw_usage = data.get("usageMetadata")
        if isinstance(raw_usage, dict):
            in_tok = int(raw_usage.get("promptTokenCount") or 0)
            out_tok = int(raw_usage.get("candidatesTokenCount") or 0)
            tot_tok = int(raw_usage.get("totalTokenCount") or (in_tok + out_tok))
            usage_obj = TokenUsage(
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=tot_tok,
            )

        return LLMResponse(
            content="".join(text_chunks),
            provider=self.provider,
            model=self.model,
            tool_calls=tuple(parsed_tool_calls),
            usage=usage_obj,
        )

    async def healthcheck(self) -> tuple[bool, str]:
        if not self.api_key:
            return False, "API key mancante per Gemini."

        url = f"{GEMINI_API_BASE}/models/{self.model}"
        owns_client = self._client is None
        http = self._client or httpx.AsyncClient(timeout=10.0)
        try:
            resp = await http.get(url, params={"key": self.api_key})
            if resp.status_code < 400:
                return True, f"Connessione a Gemini ({self.model}) riuscita."
            return False, f"HTTP {resp.status_code}: {resp.text[:200]}"
        except httpx.HTTPError as exc:
            return False, f"Impossibile raggiungere Gemini: {exc}"
        finally:
            if owns_client:
                await http.aclose()
