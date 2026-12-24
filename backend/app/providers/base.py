from dataclasses import dataclass
from typing import Any, Literal, Protocol


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: tuple[ToolCall, ...] | None = None
    tool_call_id: str | None = None
    name: str | None = None


@dataclass(frozen=True)
class LLMResponse:
    content: str
    provider: str
    model: str
    tool_calls: tuple[ToolCall, ...] = ()
    usage: TokenUsage | None = None


class AIProviderError(Exception):
    """Structured error raised by an LLM provider."""

    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class LLMProvider(Protocol):
    async def generate(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.3,
        json_mode: bool = False,
        tools: list[ToolDefinition] | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse: ...

    async def healthcheck(self) -> tuple[bool, str]: ...
