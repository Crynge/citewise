"""Project configuration.

A Citewise project is a TOML file that names the brand you track, the competitors you
compare against, the prompts real buyers type into AI assistants, and the engines to ask.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MODELS = {
    "openai": "gpt-4.1-mini",
    "anthropic": "claude-sonnet-4-5",
    "gemini": "gemini-2.5-flash",
    "perplexity": "sonar",
    "ollama": "llama3.1",
    "openai_compatible": "",
    "mock": "mock-1",
}

API_KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "perplexity": "PERPLEXITY_API_KEY",
    "openai_compatible": "OPENAI_COMPATIBLE_API_KEY",
}


class ConfigError(ValueError):
    """Raised when a project file is missing something Citewise needs."""


@dataclass(slots=True)
class Entity:
    """A brand or competitor to look for in answers."""

    name: str
    aliases: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)

    @property
    def terms(self) -> list[str]:
        seen: list[str] = []
        for term in [self.name, *self.aliases]:
            if term and term.lower() not in (t.lower() for t in seen):
                seen.append(term)
        return seen


@dataclass(slots=True)
class Prompt:
    text: str
    topic: str = "general"
    intent: str = "discovery"


@dataclass(slots=True)
class EngineConfig:
    name: str
    provider: str
    model: str
    web_search: bool = True
    base_url: str | None = None
    api_key_env: str | None = None
    temperature: float | None = None

    def api_key(self) -> str | None:
        env = self.api_key_env or API_KEY_ENV.get(self.provider)
        return os.environ.get(env) if env else None


@dataclass(slots=True)
class Settings:
    samples: int = 1
    concurrency: int = 4
    timeout: float = 90.0
    max_retries: int = 3
    database: str = "citewise.db"
    system_prompt: str | None = None


@dataclass(slots=True)
class Project:
    name: str
    brand: Entity
    competitors: list[Entity]
    prompts: list[Prompt]
    engines: list[EngineConfig]
    settings: Settings = field(default_factory=Settings)

    @property
    def entities(self) -> list[Entity]:
        return [self.brand, *self.competitors]


def _entity(raw: dict | str, where: str) -> Entity:
    if isinstance(raw, str):
        return Entity(name=raw)
    if not isinstance(raw, dict) or not raw.get("name"):
        raise ConfigError(f"{where} needs a name")
    return Entity(
        name=str(raw["name"]),
        aliases=[str(a) for a in raw.get("aliases", [])],
        domains=[normalize_domain(d) for d in raw.get("domains", [])],
    )


def normalize_domain(value: str) -> str:
    value = value.strip().lower()
    for prefix in ("https://", "http://"):
        if value.startswith(prefix):
            value = value[len(prefix):]
    value = value.split("/")[0].split(":")[0]
    return value[4:] if value.startswith("www.") else value


def parse_project(data: dict) -> Project:
    if "brand" not in data:
        raise ConfigError("the project needs a [brand] table")
    brand = _entity(data["brand"], "brand")
    competitors = [_entity(c, f"competitor {i + 1}") for i, c in enumerate(data.get("competitors", []))]

    prompts: list[Prompt] = []
    for i, raw in enumerate(data.get("prompts", [])):
        if isinstance(raw, str):
            prompts.append(Prompt(text=raw))
        elif isinstance(raw, dict) and raw.get("text"):
            prompts.append(Prompt(text=raw["text"], topic=raw.get("topic", "general"),
                                  intent=raw.get("intent", "discovery")))
        else:
            raise ConfigError(f"prompt {i + 1} needs text")
    if not prompts:
        raise ConfigError("add at least one prompt")

    engines: list[EngineConfig] = []
    for i, raw in enumerate(data.get("engines", [])):
        provider = raw.get("provider")
        if provider not in DEFAULT_MODELS:
            raise ConfigError(f"engine {i + 1}: unknown provider {provider!r}; use one of {sorted(DEFAULT_MODELS)}")
        model = raw.get("model") or DEFAULT_MODELS[provider]
        if not model:
            raise ConfigError(f"engine {i + 1}: provider {provider} needs a model")
        engines.append(EngineConfig(
            name=raw.get("name") or f"{provider}:{model}",
            provider=provider,
            model=model,
            web_search=bool(raw.get("web_search", True)),
            base_url=raw.get("base_url"),
            api_key_env=raw.get("api_key_env"),
            temperature=raw.get("temperature"),
        ))
    if not engines:
        raise ConfigError("add at least one [[engines]] entry")
    names = [e.name for e in engines]
    if len(set(names)) != len(names):
        raise ConfigError("engine names must be unique")

    s = data.get("settings", {})
    settings = Settings(
        samples=max(1, int(s.get("samples", 1))),
        concurrency=max(1, int(s.get("concurrency", 4))),
        timeout=float(s.get("timeout", 90)),
        max_retries=max(0, int(s.get("max_retries", 3))),
        database=str(s.get("database", "citewise.db")),
        system_prompt=s.get("system_prompt"),
    )
    return Project(name=data.get("name", brand.name), brand=brand, competitors=competitors,
                   prompts=prompts, engines=engines, settings=settings)


def load_project(path: str | Path) -> Project:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"{path} does not exist; run `citewise init` to create one")
    with path.open("rb") as fh:
        return parse_project(tomllib.load(fh))
