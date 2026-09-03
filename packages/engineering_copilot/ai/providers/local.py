"""Deterministic local providers for tests, air-gapped demos, and LLM-unavailable fallback."""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Iterator
from typing import Any

from engineering_copilot.ai.interfaces import (
    ChatMessage,
    ChatResult,
    EmbeddingProvider,
    LLMProvider,
    Reranker,
    ToolCall,
    ToolSpec,
    VisionModel,
)


class LocalHashEmbeddings(EmbeddingProvider):
    """Stable hashing embeddings so hybrid search works without an embedding API."""

    def __init__(self, dim: int = 384) -> None:
        self.name = "local-hash"
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [_hash_vector(t, self.dim) for t in texts]


class LocalLexicalReranker(Reranker):
    def __init__(self) -> None:
        self.name = "local-lexical"

    def rerank(self, query: str, documents: list[str], *, top_k: int = 10) -> list[tuple[int, float]]:
        q = set(_tokens(query))
        scored: list[tuple[int, float]] = []
        for i, doc in enumerate(documents):
            d = _tokens(doc)
            if not d:
                scored.append((i, 0.0))
                continue
            overlap = len(q.intersection(d))
            scored.append((i, overlap / max(1, math.sqrt(len(q) * len(set(d))))))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]


class MockLLM(LLMProvider):
    """Grounded extractive fallback. Does not invent citations or pretend to be a frontier model."""

    def __init__(self) -> None:
        self.name = "mock"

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
        user = next((m.content for m in reversed(messages) if m.role == "user" and m.name is None), "")
        data_blobs = [m.content for m in messages if m.name in {"retrieved_data", "tool_data"}]
        if tools and not any(m.name == "tool_data" for m in messages):
            # Ask the runtime to retrieve first.
            first = tools[0]
            return ChatResult(
                text="",
                tool_calls=[
                    ToolCall(
                        id="mock-tool-1",
                        name=first.name,
                        arguments=_heuristic_args(first.name, user),
                    )
                ],
                model="mock-extractive",
                provider=self.name,
                finish_reason="tool_calls",
            )
        answer = _extractive_answer(user, data_blobs)
        return ChatResult(
            text=answer,
            model="mock-extractive",
            provider=self.name,
            input_tokens=sum(len(m.content) // 4 for m in messages),
            output_tokens=len(answer) // 4,
        )

    def stream(self, messages: list[ChatMessage], **kwargs: Any) -> Iterator[str]:
        result = self.chat(messages, **kwargs)
        yield result.text


class LocalVision(VisionModel):
    def __init__(self) -> None:
        self.name = "local-vision"

    def describe(self, image_bytes: bytes, prompt: str) -> str:
        return (
            "Vision model is not configured. The system will not invent drawing geometry. "
            f"Image size={len(image_bytes)} bytes. Prompt={prompt[:120]}"
        )


def _hash_vector(text: str, dim: int) -> list[float]:
    vec = [0.0] * dim
    for tok in _tokens(text):
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        for i in range(0, min(len(digest) - 1, dim)):
            vec[i % dim] += ((digest[i] / 255.0) - 0.5)
    # L2 normalize
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9\-_.]{1,}", text.lower())


def _heuristic_args(tool: str, user: str) -> dict[str, Any]:
    if "search" in tool:
        return {"query": user[:500]}
    if tool.startswith("get_") or tool.startswith("find_") or tool.startswith("trace_"):
        codes = re.findall(r"\b(?:ECO|NCR|REQ|TKT|DWG|HV|VS|CAPA|SOP)-[A-Z0-9]+\b", user, re.I)
        if codes:
            return {"code": codes[0].upper()}
        return {"query": user[:500]}
    return {"query": user[:500]}


def _extractive_answer(question: str, blobs: list[str]) -> str:
    if not blobs:
        return (
            "Evidence is insufficient to answer this question from the engineering knowledge base. "
            "No authorized documents or entities were retrieved."
        )
    joined = "\n".join(blobs)
    # Keep a grounded excerpt rather than generating unsupported claims.
    excerpt = joined[:1800]
    return (
        "The following answer is grounded only in retrieved engineering records.\n\n"
        f"Question: {question}\n\n"
        f"Evidence excerpt:\n{excerpt}\n\n"
        "If this excerpt does not fully answer the question, evidence is insufficient "
        "and a human engineer should review the cited sources."
    )
