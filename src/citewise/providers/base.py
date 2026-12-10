from __future__ import annotations

import re
from dataclasses import dataclass, field

import httpx

from ..config import EngineConfig

URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)


@dataclass(slots=True)
class Citation:
    url: str
    title: str | None = None


@dataclass(slots=True)
class Answer:
    text: str
    citations: list[Citation] = field(default_factory=list)
    model: str | None = None


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, retryable: bool = False, status: int | None = None):
        super().__init__(message)
        self.retryable = retryable
        self.status = status


class Provider:
    """One AI engine. Subclasses turn a prompt into an :class:`Answer`."""

    name = "base"

    def __init__(self, engine: EngineConfig):
        self.engine = engine

    async def ask(self, client: httpx.AsyncClient, prompt: str, system: str | None = None, sample: int = 0) -> Answer:
        raise NotImplementedError

    def _key(self) -> str:
        key = self.engine.api_key()
        if not key:
            raise ProviderError(
                f"{self.engine.name}: no API key found. Set {self.engine.api_key_env or 'the provider key'}"
                " in your environment.")
        return key

    async def _post(self, client: httpx.AsyncClient, url: str, *, json: dict, headers: dict) -> dict:
        try:
            resp = await client.post(url, json=json, headers=headers)
        except httpx.TimeoutException as exc:
            raise ProviderError(f"{self.engine.name}: request timed out", retryable=True) from exc
        except httpx.TransportError as exc:
            raise ProviderError(f"{self.engine.name}: network error: {exc}", retryable=True) from exc
        if resp.status_code >= 400:
            retryable = resp.status_code in (408, 409, 425, 429) or resp.status_code >= 500
            snippet = resp.text[:300].replace("\n", " ")
            raise ProviderError(f"{self.engine.name}: HTTP {resp.status_code}: {snippet}",
                                retryable=retryable, status=resp.status_code)
        return resp.json()


def urls_in_text(text: str) -> list[Citation]:
    seen: dict[str, Citation] = {}
    for match in URL_RE.findall(text or ""):
        url = match.rstrip(".,;:!?")
        seen.setdefault(url, Citation(url=url))
    return list(seen.values())


def dedupe(citations: list[Citation]) -> list[Citation]:
    out: dict[str, Citation] = {}
    for c in citations:
        if c.url and c.url not in out:
            out[c.url] = c
        elif c.url in out and not out[c.url].title and c.title:
            out[c.url].title = c.title
    return list(out.values())
