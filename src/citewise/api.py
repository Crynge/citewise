"""Read-only HTTP API and dashboard over a Citewise database."""

from __future__ import annotations

from importlib import resources

from .report import compare, run_summary
from .store import Store


def create_app(db_path: str = "citewise.db"):
    try:
        from fastapi import FastAPI, HTTPException
        from fastapi.responses import HTMLResponse
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise SystemExit("The dashboard needs the server extra: pip install 'citewise[server]'") from exc

    store = Store(db_path)
    app = FastAPI(title="Citewise", version="0.1.0",
                  description="AI search visibility for your brand across answer engines.")

    def _summary(run_id: int) -> dict:
        try:
            return run_summary(store, run_id)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/", response_class=HTMLResponse)
    def dashboard() -> str:
        return resources.files("citewise").joinpath("dashboard/index.html").read_text(encoding="utf-8")

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/runs")
    def runs() -> list[dict]:
        return [{"id": r.id, "project": r.project, "brand": r.brand, "started_at": r.started_at,
                 "finished_at": r.finished_at} for r in store.runs()]

    @app.get("/api/runs/latest")
    def latest() -> dict:
        run = store.latest_run()
        if not run:
            raise HTTPException(404, "no runs yet; run `citewise run` or `citewise demo` first")
        return _summary(run.id)

    @app.get("/api/runs/{run_id}")
    def summary(run_id: int) -> dict:
        return _summary(run_id)

    @app.get("/api/runs/{run_id}/answers")
    def answers(run_id: int, engine: str | None = None, prompt: str | None = None) -> list[dict]:
        rows = store.answers(run_id)
        if engine:
            rows = [r for r in rows if r["engine"] == engine]
        if prompt:
            rows = [r for r in rows if prompt.lower() in r["prompt"].lower()]
        return rows

    @app.get("/api/trend")
    def trend(project: str | None = None) -> list[dict]:
        out = []
        for r in store.runs(project):
            s = run_summary(store, r.id)
            out.append({"run": r.id, "started_at": r.started_at, **{k: s["brand"][k] for k in (
                "visibility", "mention_rate", "citation_rate", "share_of_voice")}})
        return out

    @app.get("/api/compare")
    def diff(old: int, new: int) -> dict:
        try:
            return compare(store, old, new)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc

    return app
