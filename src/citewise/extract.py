"""Turn a free-text AI answer into structured visibility signals.

For every tracked entity we find whether it is mentioned, how often, where it first appears
relative to the others, its place in any ranked list, the tone of the words around it, and
which cited sources belong to it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import urlparse

from .config import Entity, normalize_domain
from .providers.base import Citation

# Second-level suffixes where the registrable domain has three labels (example.co.uk).
MULTI_PART_SUFFIXES = {
    "co.uk", "org.uk", "ac.uk", "gov.uk", "co.in", "net.in", "org.in", "gov.in", "com.au", "net.au",
    "org.au", "co.nz", "co.jp", "ne.jp", "com.br", "com.mx", "com.sg", "com.tr", "co.za", "com.cn",
    "com.hk", "co.kr", "com.ar", "com.my", "com.ph", "com.pk", "com.ng", "co.id", "com.vn", "com.sa",
}

# Grounding redirect hosts that hide the real source behind a token; the title names the site.
REDIRECT_HOSTS = {"vertexaisearch.cloud.google.com", "grounding-api-redirect.google.com"}

POSITIVE = {
    "best", "leading", "top", "excellent", "great", "recommended", "reliable", "trusted", "strong",
    "popular", "innovative", "affordable", "value", "outstanding", "standout", "stands", "favorite",
    "powerful", "intuitive", "easy", "fast", "proven", "award", "award-winning", "impressive",
    "loved", "praised", "solid", "robust", "superior", "ideal", "effective", "excels", "known",
}
NEGATIVE = {
    "expensive", "poor", "slow", "worst", "bad", "complaints", "complaint", "lawsuit", "scam",
    "outdated", "limited", "lacks", "lacking", "unreliable", "overpriced", "mixed", "issues",
    "problems", "buggy", "difficult", "confusing", "weak", "avoid", "negative", "controversy",
    "criticized", "downtime", "breach", "costly", "frustrating", "disappointing",
}
NEGATORS = {"not", "no", "never", "isn't", "isnt", "aren't", "doesn't", "doesnt", "hardly", "without"}

LIST_ITEM_RE = re.compile(r"^\s*(?:\d{1,2}[.)]|[-*•]|#{1,4})\s+(.*)$")
WORD_RE = re.compile(r"[a-z][a-z'\-]*")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")


@dataclass(slots=True)
class Mention:
    entity: str
    is_brand: bool
    count: int
    first_offset: int
    position: int = 0  # 1 = first tracked entity named in the answer
    list_rank: int | None = None  # 1-based item number when the answer is a list
    sentiment: float = 0.0  # -1 (negative) .. 1 (positive)


@dataclass(slots=True)
class CitedSource:
    url: str
    domain: str
    title: str | None
    entity: str | None


@dataclass(slots=True)
class Analysis:
    mentions: dict[str, Mention] = field(default_factory=dict)
    citations: list[CitedSource] = field(default_factory=list)
    list_length: int = 0

    def mentioned(self, entity: str) -> bool:
        return entity in self.mentions

    def cited(self, entity: str) -> bool:
        return any(c.entity == entity for c in self.citations)


def registrable_domain(host: str) -> str:
    host = normalize_domain(host)
    parts = [p for p in host.split(".") if p]
    if len(parts) <= 2:
        return ".".join(parts)
    if ".".join(parts[-2:]) in MULTI_PART_SUFFIXES:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def citation_domain(c: Citation) -> str:
    host = urlparse(c.url).hostname or ""
    if host in REDIRECT_HOSTS and c.title and "." in c.title and " " not in c.title.strip():
        return registrable_domain(c.title)
    return registrable_domain(host)


@lru_cache(maxsize=2048)
def _term_pattern(term: str) -> re.Pattern[str]:
    pieces = [re.escape(p) for p in re.split(r"[\s\-]+", term.strip()) if p]
    body = r"[\s\-]*".join(pieces)
    return re.compile(rf"(?<![\w@/.]){body}(?![\w])", re.IGNORECASE)


def find_offsets(text: str, entity: Entity) -> list[int]:
    offsets: set[int] = set()
    for term in entity.terms:
        for m in _term_pattern(term).finditer(text):
            offsets.add(m.start())
    for domain in entity.domains:
        for m in re.finditer(rf"(?<![\w.]){re.escape(domain)}(?![\w])", text, re.IGNORECASE):
            offsets.add(m.start())
    return sorted(offsets)


def _sentence_at(text: str, offset: int) -> str:
    start = 0
    for m in SENTENCE_SPLIT_RE.finditer(text):
        if m.end() <= offset:
            start = m.end()
        else:
            break
    end_match = SENTENCE_SPLIT_RE.search(text, offset)
    end = end_match.start() if end_match else len(text)
    return text[start:end]


def sentiment_of(sentences: list[str]) -> float:
    score = 0
    hits = 0
    for sentence in sentences:
        words = WORD_RE.findall(sentence.lower())
        for i, w in enumerate(words):
            polarity = 1 if w in POSITIVE else -1 if w in NEGATIVE else 0
            if not polarity:
                continue
            if any(prev in NEGATORS for prev in words[max(0, i - 3):i]):
                polarity = -polarity
            score += polarity
            hits += 1
    if not hits:
        return 0.0
    return max(-1.0, min(1.0, score / hits))


def list_items(text: str) -> list[str]:
    items = []
    for line in text.splitlines():
        m = LIST_ITEM_RE.match(line)
        if m and m.group(1).strip():
            items.append(m.group(1))
    return items


def analyze(text: str, citations: list[Citation], brand: Entity, competitors: list[Entity]) -> Analysis:
    entities = [brand, *competitors]
    result = Analysis()
    items = list_items(text)
    result.list_length = len(items)

    for ent in entities:
        offsets = find_offsets(text, ent)
        if not offsets:
            continue
        rank = None
        for idx, item in enumerate(items, 1):
            if find_offsets(item, ent):
                rank = idx
                break
        sentences = list(dict.fromkeys(_sentence_at(text, o) for o in offsets))
        result.mentions[ent.name] = Mention(
            entity=ent.name, is_brand=ent is brand, count=len(offsets), first_offset=offsets[0],
            list_rank=rank, sentiment=round(sentiment_of(sentences), 3))

    for pos, mention in enumerate(sorted(result.mentions.values(), key=lambda m: m.first_offset), 1):
        mention.position = pos

    owners = {}
    for ent in entities:
        for d in ent.domains:
            owners[registrable_domain(d)] = ent.name
    for c in citations:
        dom = citation_domain(c)
        owner = owners.get(dom)
        if owner is None:
            host = normalize_domain(urlparse(c.url).hostname or "")
            owner = next((name for d, name in owners.items() if host.endswith("." + d)), None)
        result.citations.append(CitedSource(url=c.url, domain=dom, title=c.title, entity=owner))
    return result
