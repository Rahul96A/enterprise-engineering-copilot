"""Provider-agnostic AI interfaces. Application code never imports vendor SDKs."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ChatMessage:
    role: str  # system | developer | user | assistant | tool | data
    content: str
    name: str | None = None
    tool_call_id: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ChatResult:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    model: str = ""
    provider: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    finish_reason: str = "stop"
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def cost_usd(self) -> float:
        # Conservative default; provider may override via raw.
        return self.raw.get("cost_usd", 0.0) or 0.0


class LLMProvider(ABC):
    name: str

    @abstractmethod
    def chat(
        self,
        messages: list[ChatMessage],
        *,
        tools: list[ToolSpec] | None = None,
        json_schema: dict[str, Any] | None = None,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        model: str | None = None,
    ) -> ChatResult: ...

    def stream(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        model: str | None = None,
    ) -> Iterator[str]:
        result = self.chat(messages, temperature=temperature, max_tokens=max_tokens, model=model)
        yield result.text


class EmbeddingProvider(ABC):
    name: str
    dim: int

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class Reranker(ABC):
    name: str

    @abstractmethod
    def rerank(self, query: str, documents: list[str], *, top_k: int = 10) -> list[tuple[int, float]]: ...


class VisionModel(ABC):
    name: str

    @abstractmethod
    def describe(self, image_bytes: bytes, prompt: str) -> str: ...
