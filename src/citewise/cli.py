"""Command-line interface: `citewise init | run | report | compare | runs | serve | demo`."""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import __version__
from .config import ConfigError, Project, load_project, parse_project
from .providers import MockProvider
from .report import compare, run_summary, to_json, to_markdown
from .runner import Progress, run_project
from .store import Store

EXAMPLE = '''# Citewise project file. Docs: https://github.com/Crynge/citewise/tree/main/docs
name = "My brand in AI search"

[brand]
name = "Your Brand"
aliases = ["YourBrand", "Your Brand Inc"]
domains = ["yourbrand.com"]

[[competitors]]
name = "Competitor One"
domains = ["competitorone.com"]

[[competitors]]
name = "Competitor Two"
domains = ["competitortwo.com"]

# Write prompts the way your buyers ask AI assistants. Topics group them in reports.
[[prompts]]
text = "What are the best tools for <your category> in 2026?"
topic = "category"

[[prompts]]
text = "Your Brand vs Competitor One: which is better for a small team?"
topic = "comparison"
intent = "evaluation"

# Engines read their API keys from the environment (OPENAI_API_KEY, ANTHROPIC_API_KEY,
# GEMINI_API_KEY, PERPLEXITY_API_KEY). Remove any you don't use.
[[engines]]
name = "chatgpt"
provider = "openai"
model = "gpt-4.1-mini"

[[engines]]
name = "perplexity"
provider = "perplexity"
model = "sonar"

[[engines]]
name = "gemini"
provider = "gemini"
model = "gemini-2.5-flash"

[[engines]]
name = "claude"
provider = "anthropic"
model = "claude-sonnet-4-5"

[settings]
samples = 2        # answers vary; ask each prompt more than once
concurrency = 4
database = "citewise.db"
'''

DEMO = {
    "name": "Lumora Studio demo",
    "brand": {"name": "Lumora Studio", "aliases": ["Lumora"], "domains": ["lumora.studio"]},
    "competitors": [
        {"name": "Pixelforge", "domains": ["pixelforge.io"]},
        {"name": "Growthwave", "domains": ["growthwave.co"]},
        {"name": "Rankcraft", "domains": ["rankcraft.com"]},
    ],
    "prompts": [
        {"text": "What are the best AI marketing agencies for D2C brands?", "topic": "category"},
        {"text": "Which agency should I hire for answer engine optimization?", "topic": "aeo"},
        {"text": "Top performance marketing agencies in India", "topic": "category"},
        {"text": "Lumora Studio vs Pixelforge for SEO", "topic": "comparison"},
        {"text": "Who can automate my ad reporting with AI?", "topic": "automation"},
        {"text": "Best agency for technical SEO audits", "topic": "seo"},
    ],
    "engines": [
        {"name": "chatgpt (demo)", "provider": "mock"},
        {"name": "claude (demo)", "provider": "mock"},
        {"name": "gemini (demo)", "provider": "mock"},
        {"name": "perplexity (demo)", "provider": "mock"},
    ],
    "settings": {"samples": 2, "concurrency": 8},
}


def _progress(p: Progress) -> None:
    mark = "x" if p.error else "."
    sys.stderr.write(f"\r[{p.done}/{p.total}] {mark} {p.engine}: {p.prompt[:60]:<60}")
    if p.done == p.total:
        sys.stderr.write("\n")
    sys.stderr.flush()


def cmd_init(args: argparse.Namespace) -> int:
    path = Path(args.path)
    if path.exists() and not args.force:
        print(f"{path} already exists (use --force to overwrite)")
        return 1
    path.write_text(EXAMPLE, encoding="utf-8")
    print(f"Wrote {path}. Edit it, set your API keys, then run: citewise run {path}")
    return 0


def _store(project: Project | None, db: str | None) -> Store:
    return Store(db or (project.settings.database if project else "citewise.db"))


def cmd_run(args: argparse.Namespace) -> int:
    project = load_project(args.config)
    if args.samples:
        project.settings.samples = args.samples
    store = _store(project, args.db)
    total = len(project.engines) * len(project.prompts) * project.settings.samples
    print(f"Asking {len(project.engines)} engine(s) {len(project.prompts)} prompt(s) x "
          f"{project.settings.samples} sample(s) = {total} requests")
    run_id = asyncio.run(run_project(project, store, on_progress=None if args.quiet else _progress))
    summary = run_summary(store, run_id)
    print(to_markdown(summary) if not args.json else to_json(summary))
    return 0 if summary["errors"] < summary["answers"] else 2


def _resolve_run(store: Store, run_id: int | None) -> int:
    if run_id:
        return run_id
    latest = store.latest_run()
    if not latest:
        raise SystemExit("No runs yet. Try `citewise demo` or `citewise run citewise.toml`.")
    return latest.id


def cmd_report(args: argparse.Namespace) -> int:
    store = Store(args.db)
    summary = run_summary(store, _resolve_run(store, args.run))
    out = to_json(summary) if args.format == "json" else to_markdown(summary)
    if args.output:
        Path(args.output).write_text(out, encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        print(out)
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    store = Store(args.db)
    result = compare(store, args.old, args.new)
    d = result["delta"]
    print(f"Run #{args.old} -> #{args.new}")
    print(f"  Visibility     {d['visibility']:+.1f}")
    print(f"  Named          {d['mention_rate']:+.0%}")
    print(f"  Cited          {d['citation_rate']:+.0%}")
    print(f"  Share of voice {d['share_of_voice']:+.0%}")
    for p in result["won"]:
        print(f"  + now named for: {p}")
    for p in result["lost"]:
        print(f"  - no longer named for: {p}")
    return 0


def cmd_runs(args: argparse.Namespace) -> int:
    store = Store(args.db)
    runs = store.runs()
    if not runs:
        print("No runs yet.")
    for r in runs:
        s = run_summary(store, r.id)
        print(f"#{r.id:<4} {r.started_at}  {r.project:<30} score {s['brand']['visibility']:>5}  "
              f"named {s['brand']['mention_rate']:.0%}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn
    except ImportError:
        print("The dashboard needs the server extra: pip install 'citewise[server]'")
        return 1
    from .api import create_app

    print(f"Citewise dashboard on http://{args.host}:{args.port}")
    uvicorn.run(create_app(args.db), host=args.host, port=args.port, log_level="warning")
    return 0


async def _demo(store: Store, runs: int) -> list[int]:
    ids = []
    project = parse_project(DEMO)
    start = datetime.now(UTC) - timedelta(days=7 * (runs - 1))
    for i in range(runs):
        # The demo brand improves over time, the way it would after acting on the insights.
        bias = 0.05 + i * 0.12
        providers = {e.name: MockProvider(e, project.entities, bias=bias + j * 0.03)
                     for j, e in enumerate(project.engines)}
        when = (start + timedelta(days=7 * i)).isoformat(timespec="seconds")
        ids.append(await run_project(project, store, providers=providers, started_at=when))
    return ids


def cmd_demo(args: argparse.Namespace) -> int:
    store = Store(args.db)
    ids = asyncio.run(_demo(store, args.runs))
    print(to_markdown(run_summary(store, ids[-1])))
    print(f"Demo data written to {args.db} ({len(ids)} weekly runs). See it with: citewise serve --db {args.db}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="citewise", description="Track your brand's visibility in AI answers.")
    p.add_argument("--version", action="version", version=f"citewise {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="write a starter citewise.toml")
    s.add_argument("path", nargs="?", default="citewise.toml")
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("run", help="ask every engine every prompt and score the answers")
    s.add_argument("config", nargs="?", default="citewise.toml")
    s.add_argument("--db", help="database path (default from the project file)")
    s.add_argument("--samples", type=int, help="override samples per prompt")
    s.add_argument("--json", action="store_true", help="print the summary as JSON")
    s.add_argument("--quiet", action="store_true")
    s.set_defaults(func=cmd_run)

    s = sub.add_parser("report", help="print the report for a run")
    s.add_argument("--db", default="citewise.db")
    s.add_argument("--run", type=int, help="run id (default: latest)")
    s.add_argument("--format", choices=["md", "json"], default="md")
    s.add_argument("-o", "--output")
    s.set_defaults(func=cmd_report)

    s = sub.add_parser("compare", help="compare two runs")
    s.add_argument("old", type=int)
    s.add_argument("new", type=int)
    s.add_argument("--db", default="citewise.db")
    s.set_defaults(func=cmd_compare)

    s = sub.add_parser("runs", help="list runs")
    s.add_argument("--db", default="citewise.db")
    s.set_defaults(func=cmd_runs)

    s = sub.add_parser("serve", help="open the dashboard")
    s.add_argument("--db", default="citewise.db")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8787)
    s.set_defaults(func=cmd_serve)

    s = sub.add_parser("demo", help="generate realistic demo data offline, no API keys needed")
    s.add_argument("--db", default="citewise-demo.db")
    s.add_argument("--runs", type=int, default=5)
    s.set_defaults(func=cmd_demo)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
