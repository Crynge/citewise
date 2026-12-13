# Engines and API keys

| Provider | `provider =` | Key variable | Web search | Default model |
|---|---|---|---|---|
| OpenAI (ChatGPT) | `openai` | `OPENAI_API_KEY` | Responses API `web_search` tool | `gpt-4.1-mini` |
| Anthropic (Claude) | `anthropic` | `ANTHROPIC_API_KEY` | Messages API `web_search` tool | `claude-sonnet-4-5` |
| Google Gemini | `gemini` | `GEMINI_API_KEY` | Grounding with Google Search | `gemini-2.5-flash` |
| Perplexity | `perplexity` | `PERPLEXITY_API_KEY` | Always on (Sonar) | `sonar` |
| Ollama (local) | `ollama` | none | No; shows what the model learned in training | `llama3.1` |
| Any OpenAI-compatible API | `openai_compatible` | `OPENAI_COMPATIBLE_API_KEY` or `api_key_env` | Depends on the API | set `model` |
| Offline demo | `mock` | none | Simulated | `mock-1` |

Pick any model your account can use with `model = "..."`. Turn web search off for an engine with
`web_search = false` to measure what the model knows without browsing.

## Examples

```toml
[[engines]]
name = "chatgpt"
provider = "openai"
model = "gpt-4.1-mini"

[[engines]]
name = "openrouter-llama"
provider = "openai_compatible"
base_url = "https://openrouter.ai/api/v1"
model = "meta-llama/llama-3.3-70b-instruct"
api_key_env = "OPENROUTER_API_KEY"

[[engines]]
name = "local"
provider = "ollama"
model = "llama3.2:3b"
base_url = "http://localhost:11434"
```

A complete, runnable local-only project file is in
[`examples/ollama.toml`](../examples/ollama.toml): pull the model with
`ollama pull llama3.2:3b`, then run `citewise run --config examples/ollama.toml`.
No API key is needed.

## Cost

Each run makes `engines x prompts x samples` requests. Web search adds a per-call fee on some
APIs, so start with a few prompts and `samples = 1`, then grow.
