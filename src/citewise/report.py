"""Markdown and JSON reports, plus run-to-run comparison."""

from __future__ import annotations

import json

from .recommend import build_insights, gap_prompts
from .scoring import summarize
from .store import Store


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{x:.0%}"


def _num(x: float | None, digits: int = 1) -> str:
    return "-" if x is None else f"{x:.{digits}f}"


def run_summary(store: Store, run_id: int) -> dict:
    run = store.run(run_id)
    if run is None:
        raise KeyError(f"run {run_id} not found")
    answers = store.answers(run_id)
    brand = run.config["brand"]["name"]
    entities = [brand] + [c["name"] for c in run.config.get("competitors", [])]
    owned = set(run.config["brand"].get("domains", []))
    summary = summarize(answers, brand, entities)
    summary["run"] = {"id": run.id, "project": run.project, "started_at": run.started_at,
                      "finished_at": run.finished_at}
    summary["insights"] = [i.to_dict() for i in build_insights(
        answers, brand, entities[1:], owned)]
    summary["gaps"] = gap_prompts(answers, brand)
    return summary


def compare(store: Store, old_id: int, new_id: int) -> dict:
    old, new = run_summary(store, old_id), run_summary(store, new_id)
    keys = ["visibility", "mention_rate", "citation_rate", "share_of_voice"]
    delta = {k: round((new["brand"][k] or 0) - (old["brand"][k] or 0), 4) for k in keys}
    old_gaps = {g["prompt"] for g in old["gaps"]}
    new_gaps = {g["prompt"] for g in new["gaps"]}
    return {"old": old_id, "new": new_id, "delta": delta,
            "won": sorted(old_gaps - new_gaps), "lost": sorted(new_gaps - old_gaps)}


def to_markdown(summary: dict) -> str:
    b = summary["brand"]
    run = summary["run"]
    lines = [
        f"# Citewise report: {b['entity']}",
        "",
        f"Run #{run['id']} for **{run['project']}**, started {run['started_at']}. "
        f"{summary['answers']} answers, {summary['errors']} errors.",
        "",
        f"## Visibility score: {b['visibility']}/100",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Named in answers | {_pct(b['mention_rate'])} ({b['mentions']}/{b['answers']}) |",
        f"| Your site cited | {_pct(b['citation_rate'])} ({b['citations']}/{b['answers']}) |",
        f"| Share of voice | {_pct(b['share_of_voice'])} |",
        f"| Average position | {_num(b['avg_position'])} |",
        f"| Average list rank | {_num(b['avg_list_rank'])} |",
        f"| Sentiment (-1 to 1) | {_num(b['sentiment'], 2)} |",
        "",
        "## Leaderboard",
        "",
        "| # | Brand | Score | Named | Cited | Share of voice |",
        "|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(summary["leaderboard"], 1):
        name = f"**{r['entity']}**" if r["entity"] == b["entity"] else r["entity"]
        lines.append(f"| {i} | {name} | {r['visibility']} | {_pct(r['mention_rate'])} | "
                     f"{_pct(r['citation_rate'])} | {_pct(r['share_of_voice'])} |")
    lines += ["", "## By engine", "", "| Engine | Score | Named | Cited | Position |", "|---|---|---|---|---|"]
    for eng, m in sorted(summary["by_engine"].items(), key=lambda x: -x[1]["visibility"]):
        lines.append(f"| {eng} | {m['visibility']} | {_pct(m['mention_rate'])} | {_pct(m['citation_rate'])} | "
                     f"{_num(m['avg_position'])} |")
    if len(summary["by_topic"]) > 1:
        lines += ["", "## By topic", "", "| Topic | Score | Named |", "|---|---|---|"]
        for topic, m in sorted(summary["by_topic"].items(), key=lambda x: -x[1]["visibility"]):
            lines.append(f"| {topic} | {m['visibility']} | {_pct(m['mention_rate'])} |")
    if summary["insights"]:
        lines += ["", "## What to do next", ""]
        for i, ins in enumerate(summary["insights"], 1):
            lines.append(f"{i}. **{ins['title']}.** {ins['detail']}")
            for ev in ins["evidence"]:
                lines.append(f"   - {ev}")
    lines.append("")
    return "\n".join(lines)


def to_json(summary: dict) -> str:
    return json.dumps(summary, indent=2)
