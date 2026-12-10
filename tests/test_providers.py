import httpx
import pytest
import respx

from citewise.config import EngineConfig
from citewise.providers import ProviderError, build_provider
from citewise.providers.engines import parse_anthropic, parse_gemini, parse_openai_responses, parse_perplexity


def test_parse_openai_responses():
    data = {"model": "m", "output": [
        {"type": "web_search_call"},
        {"type": "message", "content": [{"type": "output_text", "text": "Use Acme.",
                                          "annotations": [{"type": "url_citation", "url": "https://acmelabs.com", "title": "Acme"}]}]}]}
    a = parse_openai_responses(data)
    assert a.text == "Use Acme." and a.citations[0].url == "https://acmelabs.com"


def test_parse_anthropic_only_counts_cited_sources():
    data = {"content": [
        {"type": "server_tool_use"},
        {"type": "web_search_tool_result", "content": [{"type": "web_search_result", "url": "https://uncited.com"}]},
        {"type": "text", "text": "Acme is good", "citations": [{"type": "web_search_result_location", "url": "https://acmelabs.com", "title": "A"}]},
    ]}
    a = parse_anthropic(data)
    assert [c.url for c in a.citations] == ["https://acmelabs.com"]


def test_parse_gemini_and_perplexity():
    g = parse_gemini({"candidates": [{"content": {"parts": [{"text": "Hi"}]},
                                      "groundingMetadata": {"groundingChunks": [{"web": {"uri": "https://r/x", "title": "acmelabs.com"}}]}}]})
    assert g.text == "Hi" and g.citations[0].title == "acmelabs.com"
    with pytest.raises(ProviderError):
        parse_gemini({"promptFeedback": {"blockReason": "SAFETY"}})
    p = parse_perplexity({"choices": [{"message": {"content": "See https://x.com/a."}}],
                          "search_results": [{"url": "https://y.com", "title": "Y"}], "citations": ["https://y.com"]})
    assert [c.url for c in p.citations] == ["https://y.com", "https://x.com/a"]


@respx.mock
async def test_openai_http_and_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    route = respx.post("https://api.openai.com/v1/responses").mock(return_value=httpx.Response(200, json={
        "output": [{"type": "message", "content": [{"type": "output_text", "text": "ok", "annotations": []}]}]}))
    prov = build_provider(EngineConfig("e", "openai", "gpt-x"))
    async with httpx.AsyncClient() as client:
        ans = await prov.ask(client, "q")
    assert ans.text == "ok"
    sent = route.calls[0].request
    assert sent.headers["authorization"] == "Bearer sk-test"
    assert b'"web_search"' in sent.content


@respx.mock
async def test_retryable_status(monkeypatch):
    monkeypatch.setenv("PERPLEXITY_API_KEY", "k")
    respx.post("https://api.perplexity.ai/chat/completions").mock(return_value=httpx.Response(429, text="slow down"))
    prov = build_provider(EngineConfig("e", "perplexity", "sonar"))
    async with httpx.AsyncClient() as client:
        with pytest.raises(ProviderError) as exc:
            await prov.ask(client, "q")
    assert exc.value.retryable and exc.value.status == 429


async def test_missing_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    prov = build_provider(EngineConfig("claude", "anthropic", "m"))
    async with httpx.AsyncClient() as client:
        with pytest.raises(ProviderError, match="no API key"):
            await prov.ask(client, "q")


@respx.mock
async def test_ollama_local():
    respx.post("http://localhost:11434/api/chat").mock(return_value=httpx.Response(200, json={
        "model": "llama", "message": {"content": "Try https://acmelabs.com"}}))
    prov = build_provider(EngineConfig("local", "ollama", "llama"))
    async with httpx.AsyncClient() as client:
        ans = await prov.ask(client, "q")
    assert ans.citations[0].url == "https://acmelabs.com"
