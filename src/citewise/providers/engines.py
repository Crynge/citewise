"""Adapters for each AI engine's HTTP API.

Each adapter asks the engine to answer with live web search where the API supports it,
because that is what people see in the consumer apps, and collects the sources it cites.
"""

from __future__ import annotations

import httpx

from .base import Answer, Citation, Provider, ProviderError, dedupe, urls_in_text


class OpenAIProvider(Provider):
    """OpenAI Responses API, with the built-in web search tool."""

    name = "openai"

    async def ask(self, client: httpx.AsyncClient, prompt: str, system: str | None = None, sample: int = 0) -> Answer:
        body: dict = {"model": self.engine.model, "input": prompt}
        if system:
            body["instructions"] = system
        if self.engine.web_search:
            body["tools"] = [{"type": "web_search"}]
        if self.engine.temperature is not None:
            body["temperature"] = self.engine.temperature
        base = (self.engine.base_url or "https://api.openai.com/v1").rstrip("/")
        data = await self._post(client, f"{base}/responses", json=body,
                                headers={"Authorization": f"Bearer {self._key()}"})
        return parse_openai_responses(data)


def parse_openai_responses(data: dict) -> Answer:
    texts: list[str] = []
    cites: list[Citation] = []
    for item in data.get("output", []):
        if item.get("type") != "message":
            continue
        for part in item.get("content", []):
            if part.get("type") != "output_text":
                continue
            texts.append(part.get("text", ""))
            for ann in part.get("annotations", []) or []:
                if ann.get("type") == "url_citation" and ann.get("url"):
                    cites.append(Citation(url=ann["url"], title=ann.get("title")))
    text = "\n".join(t for t in texts if t)
    if not text and data.get("output_text"):
        text = data["output_text"]
    return Answer(text=text, citations=dedupe(cites + urls_in_text(text)), model=data.get("model"))


class AnthropicProvider(Provider):
    """Anthropic Messages API, with the server-side web search tool."""

    name = "anthropic"

    async def ask(self, client: httpx.AsyncClient, prompt: str, system: str | None = None, sample: int = 0) -> Answer:
        body: dict = {
            "model": self.engine.model,
            "max_tokens": 2048,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            body["system"] = system
        if self.engine.web_search:
            body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}]
        if self.engine.temperature is not None:
            body["temperature"] = self.engine.temperature
        base = (self.engine.base_url or "https://api.anthropic.com").rstrip("/")
        data = await self._post(client, f"{base}/v1/messages", json=body, headers={
            "x-api-key": self._key(),
            "anthropic-version": "2023-06-01",
        })
        return parse_anthropic(data)


def parse_anthropic(data: dict) -> Answer:
    texts: list[str] = []
    cited: list[Citation] = []
    for block in data.get("content", []):
        if block.get("type") == "text":
            texts.append(block.get("text", ""))
            for c in block.get("citations") or []:
                if c.get("url"):
                    cited.append(Citation(url=c["url"], title=c.get("title")))
    text = "".join(texts).strip()
    # Only sources the answer actually cites count; raw search results are not citations.
    return Answer(text=text, citations=dedupe(cited + urls_in_text(text)), model=data.get("model"))


class GeminiProvider(Provider):
    """Google Gemini API, grounded with Google Search."""

    name = "gemini"

    async def ask(self, client: httpx.AsyncClient, prompt: str, system: str | None = None, sample: int = 0) -> Answer:
        body: dict = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        if self.engine.web_search:
            body["tools"] = [{"google_search": {}}]
        if self.engine.temperature is not None:
            body["generationConfig"] = {"temperature": self.engine.temperature}
        base = (self.engine.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
        data = await self._post(client, f"{base}/models/{self.engine.model}:generateContent", json=body,
                                headers={"x-goog-api-key": self._key()})
        return parse_gemini(data)


def parse_gemini(data: dict) -> Answer:
    candidates = data.get("candidates") or []
    if not candidates:
        reason = (data.get("promptFeedback") or {}).get("blockReason", "no candidates")
        raise ProviderError(f"gemini returned no answer ({reason})")
    cand = candidates[0]
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))
    cites: list[Citation] = []
    meta = cand.get("groundingMetadata") or {}
    for chunk in meta.get("groundingChunks") or []:
        web = chunk.get("web") or {}
        if web.get("uri"):
            # Grounding links are redirect URLs; the title carries the real site name.
            cites.append(Citation(url=web["uri"], title=web.get("title")))
    return Answer(text=text, citations=dedupe(cites + urls_in_text(text)), model=data.get("modelVersion"))


class PerplexityProvider(Provider):
    """Perplexity Sonar API. Every answer is web-grounded."""

    name = "perplexity"

    async def ask(self, client: httpx.AsyncClient, prompt: str, system: str | None = None, sample: int = 0) -> Answer:
        messages = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": prompt}]
        body: dict = {"model": self.engine.model, "messages": messages}
        if self.engine.temperature is not None:
            body["temperature"] = self.engine.temperature
        base = (self.engine.base_url or "https://api.perplexity.ai").rstrip("/")
        data = await self._post(client, f"{base}/chat/completions", json=body,
                                headers={"Authorization": f"Bearer {self._key()}"})
        return parse_perplexity(data)


def parse_perplexity(data: dict) -> Answer:
    text = ((data.get("choices") or [{}])[0].get("message") or {}).get("content", "") or ""
    cites: list[Citation] = []
    for r in data.get("search_results") or []:
        if r.get("url"):
            cites.append(Citation(url=r["url"], title=r.get("title")))
    for url in data.get("citations") or []:
        if isinstance(url, str):
            cites.append(Citation(url=url))
    return Answer(text=text, citations=dedupe(cites + urls_in_text(text)), model=data.get("model"))


class OpenAICompatibleProvider(Provider):
    """Any Chat Completions API: OpenRouter, Groq, Together, DeepSeek, vLLM, LM Studio."""

    name = "openai_compatible"

    async def ask(self, client: httpx.AsyncClient, prompt: str, system: str | None = None, sample: int = 0) -> Answer:
        if not self.engine.base_url:
            raise ProviderError(f"{self.engine.name}: openai_compatible engines need base_url")
        messages = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": prompt}]
        body: dict = {"model": self.engine.model, "messages": messages}
        if self.engine.temperature is not None:
            body["temperature"] = self.engine.temperature
        headers = {}
        key = self.engine.api_key()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        data = await self._post(client, f"{self.engine.base_url.rstrip('/')}/chat/completions",
                                json=body, headers=headers)
        msg = ((data.get("choices") or [{}])[0].get("message") or {})
        text = msg.get("content") or ""
        cites = [Citation(url=a["url_citation"]["url"], title=a["url_citation"].get("title"))
                 for a in msg.get("annotations") or [] if a.get("type") == "url_citation"
                 and a.get("url_citation", {}).get("url")]
        return Answer(text=text, citations=dedupe(cites + urls_in_text(text)), model=data.get("model"))


class OllamaProvider(Provider):
    """A local model served by Ollama. No web search, so it shows what the model learned in training."""

    name = "ollama"

    async def ask(self, client: httpx.AsyncClient, prompt: str, system: str | None = None, sample: int = 0) -> Answer:
        messages = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": prompt}]
        body: dict = {"model": self.engine.model, "messages": messages, "stream": False}
        if self.engine.temperature is not None:
            body["options"] = {"temperature": self.engine.temperature}
        base = (self.engine.base_url or "http://localhost:11434").rstrip("/")
        data = await self._post(client, f"{base}/api/chat", json=body, headers={})
        text = (data.get("message") or {}).get("content", "")
        return Answer(text=text, citations=urls_in_text(text), model=data.get("model"))
