"""Ask every engine every prompt, concurrently, with retries, and store what comes back."""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass

import httpx

from .config import EngineConfig, Project, Prompt
from .extract import analyze
from .providers import Provider, ProviderError, build_provider
from .store import Store

DEFAULT_SYSTEM = None  # Ask like a real user would; no steering system prompt by default.


@dataclass(slots=True)
class Job:
    engine: EngineConfig
    prompt: Prompt
    sample: int


@dataclass(slots=True)
class Progress:
    done: int
    total: int
    engine: str
    prompt: str
    error: str | None


async def _ask_with_retry(provider: Provider, client: httpx.AsyncClient, job: Job, system: str | None,
                          max_retries: int) -> tuple[object, int]:
    attempt = 0
    while True:
        start = time.perf_counter()
        try:
            answer = await provider.ask(client, job.prompt.text, system, job.sample)
            return answer, int((time.perf_counter() - start) * 1000)
        except ProviderError as exc:
            if not exc.retryable or attempt >= max_retries:
                raise
            attempt += 1
            await asyncio.sleep(min(30.0, (2 ** attempt) + random.random()))


async def run_project(project: Project, store: Store, *, providers: dict[str, Provider] | None = None,
                      client: httpx.AsyncClient | None = None,
                      on_progress: Callable[[Progress], None] | None = None,
                      started_at: str | None = None) -> int:
    """Run every prompt on every engine. Returns the new run id."""
    s = project.settings
    providers = providers or {e.name: build_provider(e, project.entities) for e in project.engines}
    config_snapshot = {
        "brand": asdict(project.brand),
        "competitors": [asdict(c) for c in project.competitors],
        "engines": [{"name": e.name, "provider": e.provider, "model": e.model, "web_search": e.web_search}
                    for e in project.engines],
        "prompts": [asdict(p) for p in project.prompts],
        "samples": s.samples,
    }
    run_id = store.start_run(project.name, project.brand.name, config_snapshot, started_at=started_at)
    jobs = [Job(e, p, i) for e in project.engines for p in project.prompts for i in range(s.samples)]
    sem = asyncio.Semaphore(s.concurrency)
    done = 0
    own_client = client is None
    client = client or httpx.AsyncClient(timeout=s.timeout)

    async def work(job: Job) -> None:
        nonlocal done
        async with sem:
            provider = providers[job.engine.name]
            error = text = model = None
            latency = None
            analysis = None
            try:
                answer, latency = await _ask_with_retry(provider, client, job, s.system_prompt, s.max_retries)
                text, model = answer.text, answer.model or job.engine.model
                analysis = analyze(answer.text, answer.citations, project.brand, project.competitors)
            except ProviderError as exc:
                error = str(exc)
            except Exception as exc:  # keep the run going; record the failure
                error = f"{type(exc).__name__}: {exc}"
            store.add_answer(run_id, engine=job.engine.name, model=model or job.engine.model,
                             prompt=job.prompt.text, topic=job.prompt.topic, sample=job.sample, text=text,
                             latency_ms=latency, error=error, analysis=analysis)
            done += 1
            if on_progress:
                on_progress(Progress(done, len(jobs), job.engine.name, job.prompt.text, error))

    try:
        await asyncio.gather(*(work(j) for j in jobs))
    finally:
        if own_client:
            await client.aclose()
    store.finish_run(run_id)
    return run_id
