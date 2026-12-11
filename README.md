<div align="center">

<img src="docs/assets/logo.svg" width="96" alt="Citewise logo" />

# Citewise

### See whether ChatGPT, Claude, Gemini and Perplexity recommend your brand, and what to do when they don't.

Open-source **AI search visibility** tracking for **AEO / GEO** (answer engine and generative engine optimization).
Self-hosted, no SaaS seat fees, your data in one SQLite file.

[![CI](https://github.com/Crynge/citewise/actions/workflows/ci.yml/badge.svg)](https://github.com/Crynge/citewise/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-22c55e)](LICENSE)
[![Engines](https://img.shields.io/badge/engines-OpenAI%20·%20Anthropic%20·%20Gemini%20·%20Perplexity%20·%20Ollama-7c5cff)](docs/providers.md)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-22d3ee)](CONTRIBUTING.md)

[Quick start](#-quick-start) · [How it works](#-how-it-works) · [Scoring](docs/scoring.md) · [Engines](docs/providers.md) · [Architecture](docs/architecture.md)

<img src="docs/assets/hero.svg" alt="Citewise dashboard with visibility score, trend, leaderboard and recommendations" width="100%" />

</div>

---

## Why Citewise?

More and more buyers ask an AI assistant instead of a search engine: *"What's the best agency for technical SEO?"*
If the answer names three of your competitors and not you, you've lost the deal before you knew it existed.

Classic rank trackers can't see this. Paid AI visibility tools cost hundreds a month per brand. Citewise gives you
the same signal from your own machine or CI, with your own API keys:

- **Are you named?** For each prompt, on each engine, how often, and in what position.
- **Are you cited?** Which answers link to your site, and which third-party sites the engines trust instead.
- **How are you described?** The tone of the sentences that name you.
- **Who is winning?** A leaderboard and share of voice against the competitors you choose.
- **What should you do?** A prioritised list: content gaps, sites to get featured on, engines that ignore you.

### Who it's for

- SEO, AEO and GEO teams who need AI search visibility tracking without per-seat SaaS fees.
- Founders and marketers who want to know whether ChatGPT, Claude, Gemini and Perplexity mention and cite their brand — and which competitors win instead.
- Agencies reporting share of voice in AI answers from data they own, in one SQLite file.

## ✨ Features

| | |
|---|---|
| 🔎 **Real answers, live web search** | Uses each API's built-in web search or grounding, so you measure what users actually see. |
| 🧠 **6 engine types** | OpenAI, Anthropic, Gemini, Perplexity, Ollama, and any OpenAI-compatible API (OpenRouter, Groq, vLLM). |
| 🏷️ **Smart entity matching** | Names, aliases and domains with word boundaries; handles `Acme-Labs`, `ACME labs` and `acmelabs.com`. |
| 🔗 **Citation attribution** | Maps every cited URL to its registrable domain and owner, including Gemini's redirect links. |
| 📊 **Visibility score** | One transparent 0-100 number plus mention rate, citation rate, share of voice, position, list rank and tone. |
| 🧭 **Recommendations** | Content gaps, citation targets, negative framing, engine gaps, and the rival named first most often. |
| 📈 **History and diffs** | Every run is stored. Compare any two runs to see prompts won and lost. |
| 🖥️ **Dashboard + API** | A clean local dashboard and a REST API for your own reporting. |
| 🤖 **CI-friendly** | Run weekly in GitHub Actions and post the report to the job summary. |
| 🧪 **Offline demo** | `citewise demo` builds realistic data with no keys, so you can try everything in 10 seconds. |

## 🚀 Quick start

```bash
pip install "citewise[server] @ git+https://github.com/Crynge/citewise"

# Try it with no API keys
citewise demo
citewise serve --db citewise-demo.db      # open http://127.0.0.1:8787
```

Track your own brand:

```bash
citewise init                 # writes citewise.toml
# edit brand, competitors, prompts and engines

export OPENAI_API_KEY=...     # set the keys for the engines you keep
export PERPLEXITY_API_KEY=...
citewise run                  # asks every engine, prints the report
citewise serve                # dashboard
```

<details>
<summary><b>Example <code>citewise.toml</code></b></summary>

```toml
name = "Acme in AI search"

[brand]
name = "Acme Labs"
aliases = ["Acme"]
domains = ["acmelabs.com"]

[[competitors]]
name = "Globex"
domains = ["globex.io"]

[[prompts]]
text = "What are the best product analytics tools for startups?"
topic = "category"

[[prompts]]
text = "Acme Labs vs Globex for a 10-person team"
topic = "comparison"

[[engines]]
name = "chatgpt"
provider = "openai"
model = "gpt-4.1-mini"

[[engines]]
name = "perplexity"
provider = "perplexity"
model = "sonar"

[settings]
samples = 2
```
</details>

## 🧩 How it works

```mermaid
flowchart LR
  P[Prompts] --> R[Runner]
  R --> E1[ChatGPT] & E2[Claude] & E3[Gemini] & E4[Perplexity] & E5[Local LLM]
  E1 & E2 & E3 & E4 & E5 --> X[Extract mentions,<br/>rank, tone, citations]
  X --> DB[(SQLite)]
  DB --> S[Score + recommend]
  S --> O[Report · Dashboard · API]
```

1. **Ask.** Every engine answers every prompt, `samples` times, concurrently, with retries on rate limits.
2. **Extract.** Citewise finds your brand and each competitor, their order, list rank, tone and cited domains.
3. **Score.** A [transparent formula](docs/scoring.md) turns that into a 0-100 visibility score per engine and topic.
4. **Advise.** It ranks the actions most likely to get you named and cited more often.

## 🖥️ Commands

| Command | What it does |
|---|---|
| `citewise init` | Write a starter project file. |
| `citewise run [config]` | Ask every engine every prompt, store the answers and print the report. |
| `citewise report [--run N] [--format md\|json] [-o file]` | Print or save a report for any run. |
| `citewise compare OLD NEW` | Score changes and prompts won or lost between two runs. |
| `citewise runs` | List runs with their scores. |
| `citewise serve` | Local dashboard and REST API on port 8787. |
| `citewise demo` | Generate weeks of realistic offline data. |

### REST API

| Endpoint | Returns |
|---|---|
| `GET /api/runs` | All runs |
| `GET /api/runs/latest` | Full summary of the latest run |
| `GET /api/runs/{id}` | Summary: score, leaderboard, by engine, by topic, insights, gaps |
| `GET /api/runs/{id}/answers?engine=&prompt=` | Raw answers with mentions and citations |
| `GET /api/trend` | Score over time |
| `GET /api/compare?old=&new=` | Run-to-run diff |

## 🆚 How Citewise compares

| | Citewise | Paid AI visibility SaaS | One-off scripts |
|---|:---:|:---:|:---:|
| Self-hosted, your data | ✅ | ❌ | ✅ |
| Price | Free + API usage | $$$ / month | Free |
| Multiple engines with live web search | ✅ | ✅ | Usually one |
| Competitor share of voice | ✅ | ✅ | ❌ |
| Citation attribution | ✅ | Varies | ❌ |
| Actionable recommendations | ✅ | ✅ | ❌ |
| History, diffs, CI | ✅ | Partial | ❌ |
| Local models | ✅ | ❌ | Varies |

## 🐳 Docker

```bash
docker build -t citewise .
docker run -p 8787:8787 -v $PWD/data:/data citewise
```

Run collections in the same container with `docker run --rm -v $PWD:/work -w /work -e OPENAI_API_KEY citewise citewise run`.

## ⏱️ Track weekly in GitHub Actions

Copy [`examples/weekly-github-action.yml`](examples/weekly-github-action.yml) into your repo, add your keys as secrets,
and every Monday's report lands in the Actions job summary.

## ❓ FAQ

### How do I track whether ChatGPT mentions my brand?

Define your brand, competitors and the prompts buyers actually ask in `citewise.toml`, add your own API keys, and run `citewise run`. Citewise asks every configured engine, then reports mention rate, position, citations, tone and share of voice. Try `citewise demo` first — it needs no keys.

### Which AI search engines does it support?

Six engine types: OpenAI, Anthropic, Gemini, Perplexity, Ollama, and any OpenAI-compatible API such as OpenRouter, Groq or vLLM. Where an API offers built-in web search or grounding, Citewise uses it, so you measure answers with live sources rather than model memory alone.

### How is the visibility score calculated?

Transparently — the formula is documented in [docs/scoring.md](docs/scoring.md), combining mention and citation rates, position, list rank and tone into a 0-100 score per engine and topic. No black box.

### What does it cost to run?

The software is free and self-hosted; you pay only your own API usage for the prompts, engines and samples you configure. Local models through Ollama cost nothing per run.

### Can I track AI visibility weekly in CI?

Yes. Copy [`examples/weekly-github-action.yml`](examples/weekly-github-action.yml), add keys as secrets, and each report lands in the Actions job summary. `citewise compare` shows prompts won and lost between runs.

## 🛠️ Development

```bash
git clone https://github.com/Crynge/citewise && cd citewise
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,server]"
pytest          # tests
ruff check src tests
```

## 🗺️ Roadmap

- [ ] Google AI Overviews and Bing Copilot via SERP APIs
- [ ] Prompt discovery: suggest prompts from your keywords and Search Console queries
- [ ] Alerts to Slack and email when your score drops
- [ ] Per-page citation tracking (which of your URLs get cited)
- [ ] Multi-project workspaces in the dashboard
- [ ] LLM-based tone classifier as an option

## 🤝 Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and open an issue or pull request.
If Citewise helps you, a ⭐ helps others find it.

## 📄 License

[MIT](LICENSE)

<sub>Citewise is an independent open-source project and is not affiliated with OpenAI, Anthropic, Google or Perplexity.
Product names are trademarks of their owners.</sub>

## Related projects

- [crawlsight](https://github.com/Crynge/crawlsight) — audit whether AI crawlers can reach, read and quote your site in the first place: robots.txt, llms.txt, structured data and rendering.

Fix the plumbing with Crawlsight, measure the mentions with Citewise. If that stack helps you, a star or fork helps other AEO/GEO teams find it.
