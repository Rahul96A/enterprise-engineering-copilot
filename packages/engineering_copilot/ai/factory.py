"""Resolve providers from configuration. Default LLM is SpaceXAI (xAI OpenAI-compatible)."""

from __future__ import annotations

from engineering_copilot.ai.interfaces import EmbeddingProvider, LLMProvider, Reranker, VisionModel
from engineering_copilot.ai.providers.local import LocalHashEmbeddings, LocalLexicalReranker, LocalVision, MockLLM
from engineering_copilot.ai.providers.openai_compatible import OpenAICompatibleEmbeddings, OpenAICompatibleLLM
from engineering_copilot.config import get_settings

_llm: LLMProvider | None = None
_emb: EmbeddingProvider | None = None
_rerank: Reranker | None = None
_vision: VisionModel | None = None


def get_llm_provider(*, force: str | None = None) -> LLMProvider:
    global _llm
    settings = get_settings()
    name = (force or settings.llm_provider).lower()
    if settings.app_env == "test":
        return MockLLM()
    if _llm and force is None:
        return _llm
    provider = _build_llm(name)
    if force is None:
        _llm = provider
    return provider


def get_embedding_provider() -> EmbeddingProvider:
    global _emb
    if _emb:
        return _emb
    s = get_settings()
    name = s.embedding_provider.lower()
    if name in {"local", "hash", "mock"} or s.app_env == "test":
        _emb = LocalHashEmbeddings(dim=s.embedding_dim)
        return _emb
    api_key = s.embedding_api_key or s.effective_llm_api_key
    base = s.embedding_base_url or s.llm_base_url
    _emb = OpenAICompatibleEmbeddings(
        name=name, api_key=api_key, base_url=base, model=s.embedding_model, dim=s.embedding_dim
    )
    return _emb


def get_reranker() -> Reranker:
    global _rerank
    if _rerank is None:
        _rerank = LocalLexicalReranker()
    return _rerank


def get_vision_model() -> VisionModel:
    global _vision
    if _vision is None:
        _vision = LocalVision()
    return _vision


def get_fallback_llm() -> LLMProvider:
    name = get_settings().llm_fallback_provider.lower()
    if name in {"mock", "local"}:
        return MockLLM()
    try:
        return _build_llm(name)
    except Exception:
        return MockLLM()


def reset_providers() -> None:
    global _llm, _emb, _rerank, _vision
    _llm = _emb = _rerank = _vision = None


def _build_llm(name: str) -> LLMProvider:
    s = get_settings()
    if name in {"mock", "local"}:
        return MockLLM()
    if name in {"spacexai", "xai"}:
        return OpenAICompatibleLLM(
            name="spacexai",
            api_key=s.effective_llm_api_key,
            base_url=s.llm_base_url or "https://api.x.ai/v1",
            default_model=s.llm_model or "grok-4.6",
        )
    if name in {"openai"}:
        return OpenAICompatibleLLM(
            name="openai",
            api_key=s.effective_llm_api_key,
            base_url=s.llm_base_url or "https://api.openai.com/v1",
            default_model=s.llm_model or "gpt-4.1",
        )
    if name in {"azure_openai", "azure"}:
        return OpenAICompatibleLLM(
            name="azure_openai",
            api_key=s.effective_llm_api_key,
            base_url=s.llm_base_url,
            default_model=s.llm_model,
        )
    if name in {"ollama"}:
        return OpenAICompatibleLLM(
            name="ollama",
            api_key=s.effective_llm_api_key or "ollama",
            base_url=s.llm_base_url or "http://localhost:11434/v1",
            default_model=s.llm_model or "llama3.1",
        )
    if name == "anthropic":
        return _AnthropicAdapter()
    # Unknown names still try OpenAI-compatible so future providers can be pointed via base URL.
    return OpenAICompatibleLLM(
        name=name,
        api_key=s.effective_llm_api_key,
        base_url=s.llm_base_url,
        default_model=s.llm_model,
    )


class _AnthropicAdapter(LLMProvider):
    """Thin adapter. Uses Anthropic SDK when installed; otherwise OpenAI-compatible messages API."""

    name = "anthropic"

    def chat(self, messages, **kwargs):  # type: ignore[no-untyped-def]
        s = get_settings()
        try:
            import anthropic
        except ImportError:
            compat = OpenAICompatibleLLM(
                name="anthropic",
                api_key=s.effective_llm_api_key,
                base_url=s.llm_base_url or "https://api.anthropic.com/v1",
                default_model=s.llm_model or "claude-sonnet-4-5",
            )
            return compat.chat(messages, **kwargs)
        from engineering_copilot.ai.interfaces import ChatResult

        client = anthropic.Anthropic(api_key=s.effective_llm_api_key)
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        converted = [{"role": m.role if m.role in {"user", "assistant"} else "user", "content": m.content} for m in messages if m.role != "system"]
        resp = client.messages.create(
            model=kwargs.get("model") or s.llm_model or "claude-sonnet-4-5",
            max_tokens=kwargs.get("max_tokens") or s.llm_max_tokens,
            system=system,
            messages=converted,
            temperature=kwargs.get("temperature", 0.1),
        )
        text = "".join(getattr(b, "text", "") for b in resp.content)
        return ChatResult(
            text=text,
            model=resp.model,
            provider="anthropic",
            input_tokens=resp.usage.input_tokens,
            output_tokens=resp.usage.output_tokens,
        )
