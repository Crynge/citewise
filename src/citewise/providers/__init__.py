from __future__ import annotations

from ..config import EngineConfig, Entity
from .base import Answer, Citation, Provider, ProviderError
from .engines import (
    AnthropicProvider,
    GeminiProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    OpenAIProvider,
    PerplexityProvider,
)
from .mock import MockProvider

REGISTRY: dict[str, type[Provider]] = {
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "gemini": GeminiProvider,
    "perplexity": PerplexityProvider,
    "openai_compatible": OpenAICompatibleProvider,
    "ollama": OllamaProvider,
    "mock": MockProvider,
}


def build_provider(engine: EngineConfig, entities: list[Entity] | None = None) -> Provider:
    cls = REGISTRY[engine.provider]
    if cls is MockProvider:
        return MockProvider(engine, entities)
    return cls(engine)


__all__ = ["Answer", "Citation", "Provider", "ProviderError", "REGISTRY", "build_provider"]
