"""A deterministic offline engine for demos and tests.

It writes plausible list-style answers that mention a seeded mix of the project's brand and
competitors, so every part of Citewise can be tried without an API key.
"""

from __future__ import annotations

import hashlib
import random

import httpx

from ..config import EngineConfig, Entity
from .base import Answer, Citation, Provider

THIRD_PARTY = ["reddit.com", "g2.com", "en.wikipedia.org", "forbes.com", "capterra.com",
               "youtube.com", "medium.com", "techcrunch.com", "clutch.co"]
PRAISE = ["is a strong choice", "is widely recommended", "stands out for its results",
          "is known for excellent support", "offers great value"]
CRITIQUE = ["can be expensive", "has mixed reviews", "is slow to respond according to some users"]


class MockProvider(Provider):
    name = "mock"

    def __init__(self, engine: EngineConfig, entities: list[Entity] | None = None, bias: float | None = None):
        super().__init__(engine)
        self.entities = entities or []
        # Each mock engine favours the tracked brand a different amount, to make demos realistic.
        self.bias = bias if bias is not None else (int(hashlib.sha1(engine.name.encode()).hexdigest(), 16) % 60) / 100

    async def ask(self, client: httpx.AsyncClient | None, prompt: str, system: str | None = None, sample: int = 0) -> Answer:
        seed = int(hashlib.sha256(f"{self.engine.name}|{prompt}|{system}".encode()).hexdigest(), 16)
        rng = random.Random(seed + sample * 7919)
        if not self.entities:
            return Answer(text=f"Here is a general answer to: {prompt}", model=self.engine.model)

        brand, *rivals = self.entities
        picks = [e for e in rivals if rng.random() < 0.7]
        if rng.random() < 0.25 + self.bias:
            picks.insert(rng.randrange(len(picks) + 1), brand)
        rng.shuffle(picks)
        if not picks:
            picks = rivals[:1] or [brand]

        lines = [f"Here are some options worth considering for \"{prompt.rstrip('?')}\":", ""]
        cites: list[Citation] = []
        for i, ent in enumerate(picks, 1):
            phrase = rng.choice(CRITIQUE) if rng.random() < 0.15 else rng.choice(PRAISE)
            lines.append(f"{i}. **{ent.name}** {phrase}.")
            if ent.domains and rng.random() < 0.55:
                cites.append(Citation(url=f"https://{ent.domains[0]}/", title=ent.name))
        for domain in rng.sample(THIRD_PARTY, k=rng.randint(1, 3)):
            cites.append(Citation(url=f"https://{domain}/best-of", title=domain))
        lines += ["", "The right pick depends on your budget and goals."]
        return Answer(text="\n".join(lines), citations=cites, model=self.engine.model)
