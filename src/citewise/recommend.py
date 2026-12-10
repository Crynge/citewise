"""Turn a run into a prioritised list of things to do to win more AI answers."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass

from .scoring import group_by


@dataclass(slots=True)
class Insight:
    kind: str
    priority: int  # 1 = act first
    title: str
    detail: str
    evidence: list[str]

    def to_dict(self) -> dict:
        return asdict(self)


def gap_prompts(answers: list[dict], brand: str) -> list[dict]:
    """Prompts where rivals are named and the brand never is."""
    out = []
    for prompt, rows in group_by([a for a in answers if not a.get("error")], "prompt").items():
        brand_hits = sum(1 for a in rows if any(m["entity"] == brand for m in a["mentions"]))
        rivals = Counter(m["entity"] for a in rows for m in a["mentions"] if m["entity"] != brand)
        if brand_hits == 0 and rivals:
            out.append({"prompt": prompt, "rivals": [e for e, _ in rivals.most_common(3)],
                        "answers": len(rows)})
    return sorted(out, key=lambda g: -len(g["rivals"]))


def citation_targets(answers: list[dict], owned: set[str], limit: int = 8) -> list[tuple[str, int]]:
    """Third-party domains the engines lean on. Getting featured there is how brands get cited."""
    counts: Counter[str] = Counter()
    for a in answers:
        for domain in {c["domain"] for c in a["citations"] if not c.get("entity")}:
            if domain and domain not in owned:
                counts[domain] += 1
    return counts.most_common(limit)


def build_insights(answers: list[dict], brand: str, competitors: list[str], owned_domains: set[str]) -> list[Insight]:
    valid = [a for a in answers if not a.get("error")]
    insights: list[Insight] = []
    if not valid:
        return [Insight("setup", 1, "No answers were collected",
                        "Every request failed. Check your API keys and engine settings.", [])]

    gaps = gap_prompts(valid, brand)
    if gaps:
        insights.append(Insight(
            "content_gap", 1, f"You're missing from {len(gaps)} prompt(s) where competitors appear",
            "Publish a page that answers each of these questions directly, with a clear summary, a "
            "comparison table and FAQ schema, so answer engines have something of yours to quote.",
            [f"\"{g['prompt']}\" names {', '.join(g['rivals'])}" for g in gaps[:5]]))

    targets = citation_targets(valid, owned_domains)
    if targets:
        insights.append(Insight(
            "citation_targets", 2, "Get featured on the sites AI engines cite most",
            "These third-party sources are cited in answers to your prompts. Reviews, listicles, "
            "community threads and directory profiles there feed directly into AI answers.",
            [f"{d} cited in {n} answer(s)" for d, n in targets[:6]]))

    brand_answers = [a for a in valid if any(m["entity"] == brand for m in a["mentions"])]
    uncited = [a for a in brand_answers if not any(c.get("entity") == brand for c in a["citations"])]
    if brand_answers and len(uncited) / len(brand_answers) >= 0.5:
        insights.append(Insight(
            "citation_gap", 2, "You're named but rarely cited",
            "Engines mention you without linking to your site. Add original data, clear definitions and "
            "quotable statistics to your pages, and make sure AI crawlers can reach them.",
            [f"{len(uncited)} of {len(brand_answers)} answers that name you don't cite your domain"]))

    negatives = [a for a in brand_answers
                 if any(m["entity"] == brand and m["sentiment"] < -0.2 for m in a["mentions"])]
    if negatives:
        insights.append(Insight(
            "sentiment", 1, "Some answers describe you negatively",
            "Find the source of the criticism in the cited pages, respond publicly where you can, and "
            "publish clear, current information that addresses it.",
            [f"{a['engine']}: \"{a['prompt']}\"" for a in negatives[:5]]))

    per_engine: dict[str, float] = {}
    for engine, rows in group_by(valid, "engine").items():
        per_engine[engine] = sum(1 for a in rows if any(m["entity"] == brand for m in a["mentions"])) / len(rows)
    if len(per_engine) > 1:
        worst = min(per_engine, key=per_engine.get)
        best = max(per_engine, key=per_engine.get)
        if per_engine[best] - per_engine[worst] >= 0.3:
            insights.append(Insight(
                "engine_gap", 3, f"{worst} names you far less than {best}",
                "Engines use different indexes. Check that the crawler for this engine can reach your site "
                "and that you appear in the sources it prefers.",
                [f"{e}: named in {r:.0%} of answers" for e, r in sorted(per_engine.items(), key=lambda x: -x[1])]))

    leader_wins: dict[str, int] = defaultdict(int)
    for a in valid:
        first = min(a["mentions"], key=lambda m: m["position"], default=None)
        if first and first["entity"] != brand:
            leader_wins[first["entity"]] += 1
    if leader_wins:
        top, wins = max(leader_wins.items(), key=lambda x: x[1])
        if wins >= max(2, len(valid) // 4):
            insights.append(Insight(
                "competitor", 3, f"{top} is named first most often",
                "Study the pages engines cite for this competitor and build a stronger, more current "
                "answer to the same questions.", [f"{top} named first in {wins} of {len(valid)} answers"]))

    return sorted(insights, key=lambda i: i.priority)
