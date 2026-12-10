"""Metrics that summarise how visible each entity is across AI answers.

Visibility score (0-100) for an entity across a set of answers::

    40 x mention rate      share of answers that name the entity
  + 30 x citation rate     share of answers that cite one of its domains
  + 20 x position score    mean of 1/position (1.0 when named first, 0 when absent)
  + 10 x sentiment score   mean tone where named, scaled to 0..1, times mention rate

Each part is between 0 and 1, so the score is comparable across engines, topics and time.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass

WEIGHTS = {"mention": 40, "citation": 30, "position": 20, "sentiment": 10}


@dataclass(slots=True)
class EntityMetrics:
    entity: str
    answers: int
    mentions: int
    citations: int
    mention_rate: float
    citation_rate: float
    share_of_voice: float
    avg_position: float | None
    avg_list_rank: float | None
    sentiment: float | None
    visibility: float

    def to_dict(self) -> dict:
        return asdict(self)


def _ok(answers: list[dict]) -> list[dict]:
    return [a for a in answers if not a.get("error")]


def entity_metrics(answers: list[dict], entity: str) -> EntityMetrics:
    valid = _ok(answers)
    n = len(valid)
    mentioned = cited = 0
    positions: list[int] = []
    ranks: list[int] = []
    tones: list[float] = []
    inv_pos = 0.0
    total_mentions = entity_mentions = 0
    for a in valid:
        m = next((x for x in a["mentions"] if x["entity"] == entity), None)
        total_mentions += sum(x["count"] for x in a["mentions"])
        if m:
            mentioned += 1
            entity_mentions += m["count"]
            positions.append(m["position"])
            inv_pos += 1 / m["position"]
            tones.append(m["sentiment"])
            if m.get("list_rank"):
                ranks.append(m["list_rank"])
        if any(c.get("entity") == entity for c in a["citations"]):
            cited += 1
    mention_rate = mentioned / n if n else 0.0
    citation_rate = cited / n if n else 0.0
    position_score = inv_pos / n if n else 0.0
    sentiment = sum(tones) / len(tones) if tones else None
    sentiment_score = ((sentiment + 1) / 2 * mention_rate) if sentiment is not None else 0.0
    visibility = (WEIGHTS["mention"] * mention_rate + WEIGHTS["citation"] * citation_rate
                  + WEIGHTS["position"] * position_score + WEIGHTS["sentiment"] * sentiment_score)
    return EntityMetrics(
        entity=entity, answers=n, mentions=mentioned, citations=cited,
        mention_rate=round(mention_rate, 4), citation_rate=round(citation_rate, 4),
        share_of_voice=round(entity_mentions / total_mentions, 4) if total_mentions else 0.0,
        avg_position=round(sum(positions) / len(positions), 2) if positions else None,
        avg_list_rank=round(sum(ranks) / len(ranks), 2) if ranks else None,
        sentiment=round(sentiment, 3) if sentiment is not None else None,
        visibility=round(visibility, 1),
    )


def leaderboard(answers: list[dict], entities: list[str]) -> list[EntityMetrics]:
    rows = [entity_metrics(answers, e) for e in entities]
    return sorted(rows, key=lambda r: (-r.visibility, r.entity))


def group_by(answers: list[dict], key: str) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for a in answers:
        groups[a[key]].append(a)
    return dict(groups)


def summarize(answers: list[dict], brand: str, entities: list[str]) -> dict:
    """Everything the report and dashboard need for one run."""
    by_engine = {eng: entity_metrics(rows, brand).to_dict() for eng, rows in group_by(answers, "engine").items()}
    by_topic = {t: entity_metrics(rows, brand).to_dict() for t, rows in group_by(answers, "topic").items()}
    errors = [a for a in answers if a.get("error")]
    return {
        "brand": entity_metrics(answers, brand).to_dict(),
        "leaderboard": [r.to_dict() for r in leaderboard(answers, entities)],
        "by_engine": by_engine,
        "by_topic": by_topic,
        "answers": len(answers),
        "errors": len(errors),
    }
