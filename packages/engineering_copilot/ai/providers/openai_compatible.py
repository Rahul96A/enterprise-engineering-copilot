"""OpenAI-compatible chat/embeddings, including SpaceXAI (xAI) at https://api.x.ai/v1."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

from engineering_copilot.ai.interfaces import ChatMessage, ChatResult, EmbeddingProvider, LLMProvider, ToolCall, ToolSpec
from engineering_copilot.config import get_settings
from engineering_copilot.shared.errors import ProviderUnavailable


class OpenAICompatibleLLM(LLMProvider):
    def __init__(
        self,
        *,
        name: str,
        api_key: str,
        base_url: str,
        default_model: str,
    ) -> None:
        self.name = name
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.default_model = default_model

    def _client(self):
        from openai import OpenAI

        return OpenAI(api_key=self.api_key, base_url=self.base_url, timeout=get_settings().llm_timeout_seconds)

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        tools: list[ToolSpec] | None = None,
        json_schema: dict[str, Any] | None = None,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        model: str | None = None,
    ) -> ChatResult:
        if not self.api_key:
            raise ProviderUnavailable(f"{self.name} API key is not configured")
        model_name = model or self.default_model
        payload_messages = [{"role": _map_role(m.role), "content": m.content} for m in messages]
        kwargs: dict[str, Any] = {
            "model": model_name,
            "messages": payload_messages,
            "temperature": temperature,
            "max_tokens": max_tokens or get_settings().llm_max_tokens,
        }
        if tools:
            kwargs["tools"] = [
                {
                    "type": "function",
                    "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
                }
                for t in tools
            ]
        if json_schema:
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "agent_output", "schema": json_schema, "strict": False},
            }
        try:
            resp = self._client().chat.completions.create(**kwargs)
        except Exception as exc:
            raise ProviderUnavailable(f"{self.name} chat failed: {exc}") from exc
        choice = resp.choices[0]
        msg = choice.message
        tool_calls: list[ToolCall] = []
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {"_raw": tc.function.arguments}
            tool_calls.append(ToolCall(id=tc.id, name=tc.function.name, arguments=args))
        usage = resp.usage
        return ChatResult(
            text=msg.content or "",
            tool_calls=tool_calls,
            model=model_name,
            provider=self.name,
            input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage, "completion_tokens", 0) or 0,
            finish_reason=choice.finish_reason or "stop",
            raw={"id": getattr(resp, "id", None)},
        )

    def stream(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        model: str | None = None,
    ) -> Iterator[str]:
        if not self.api_key:
            raise ProviderUnavailable(f"{self.name} API key is not configured")
        payload = [{"role": _map_role(m.role), "content": m.content} for m in messages]
        try:
            stream = self._client().chat.completions.create(
                model=model or self.default_model,
                messages=payload,
                temperature=temperature,
                max_tokens=max_tokens or get_settings().llm_max_tokens,
                stream=True,
            )
            for event in stream:
                delta = event.choices[0].delta if event.choices else None
                if delta and delta.content:
                    yield delta.content
        except Exception as exc:
            raise ProviderUnavailable(f"{self.name} stream failed: {exc}") from exc


class OpenAICompatibleEmbeddings(EmbeddingProvider):
    def __init__(self, *, name: str, api_key: str, base_url: str, model: str, dim: int) -> None:
        self.name = name
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not self.api_key:
            raise ProviderUnavailable(f"{self.name} embedding key is not configured")
        from openai import OpenAI

        client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        # Batch to keep payloads reasonable
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            batch = texts[i : i + 64]
            resp = client.embeddings.create(model=self.model, input=batch)
            ordered = sorted(resp.data, key=lambda d: d.index)
            out.extend([d.embedding for d in ordered])
        return out


def _map_role(role: str) -> str:
    if role in {"developer", "data"}:
        return "system" if role == "developer" else "user"
    if role in {"system", "user", "assistant", "tool"}:
        return role
    return "user"
