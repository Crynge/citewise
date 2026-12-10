# Architecture

```mermaid
flowchart LR
  A[citewise.toml<br/>brand, rivals, prompts, engines] --> B[Runner<br/>async, retries, samples]
  B --> C1[OpenAI<br/>web search]
  B --> C2[Anthropic<br/>web search]
  B --> C3[Gemini<br/>Google grounding]
  B --> C4[Perplexity Sonar]
  B --> C5[Ollama / any<br/>OpenAI-compatible]
  C1 & C2 & C3 & C4 & C5 --> D[Extractor<br/>mentions, rank, tone, citations]
  D --> E[(SQLite)]
  E --> F[Scoring<br/>visibility, SoV, by engine/topic]
  F --> G[Recommendations]
  F & G --> H[Markdown / JSON report]
  F & G --> I[REST API + dashboard]
```

## Modules

| Module | Job |
|---|---|
| `config.py` | Loads and validates the TOML project file. |
| `providers/` | One adapter per engine. Each returns the answer text and the sources it cites. |
| `runner.py` | Fans out every engine x prompt x sample with a concurrency limit and exponential backoff on 429 and 5xx responses. Failures are stored, never fatal. |
| `extract.py` | Finds each entity (name, aliases, domains) with word-boundary matching, its order of appearance, its rank in any list, the tone of the sentences that name it, and which cited domains belong to it. |
| `store.py` | SQLite schema for runs, answers, mentions and citations. One file, easy to back up or commit. |
| `scoring.py` | Turns stored answers into the visibility score and its parts. See [scoring](scoring.md). |
| `recommend.py` | Finds content gaps, citation targets, negative framing, engine gaps and the competitor most often named first. |
| `report.py` | Markdown and JSON reports, and run-to-run comparison. |
| `api.py` + `dashboard/` | FastAPI app with a single-file dashboard. |

## Design choices

- **Ask like a user.** No system prompt by default, and web search on where the API offers it, because that is what people see in the consumer apps.
- **Sample more than once.** Answers vary between calls. `samples = 2` or more gives steadier numbers.
- **Only count real citations.** For Anthropic, raw search results that the answer didn't cite are ignored. Gemini's grounding redirect links are mapped back to the site via their title.
- **Keep the data.** Every answer's full text is stored, so you can re-score old runs if the scoring changes.
