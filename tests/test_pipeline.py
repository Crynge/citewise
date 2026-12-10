import httpx
from fastapi.testclient import TestClient

from citewise.api import create_app
from citewise.cli import main
from citewise.providers import Answer, Citation, Provider, ProviderError
from citewise.report import compare, run_summary, to_markdown
from citewise.runner import run_project
from citewise.scoring import entity_metrics
from citewise.store import Store


class Scripted(Provider):
    def __init__(self, engine, texts, fail_times=0):
        super().__init__(engine)
        self.texts = texts
        self.fail_times = fail_times
        self.calls = 0

    async def ask(self, client, prompt, system=None, sample=0):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise ProviderError("flaky", retryable=True)
        return Answer(self.texts[prompt], [Citation("https://acmelabs.com/x")] if "Acme" in self.texts[prompt] else [])


async def test_run_scores_and_insights(project, monkeypatch):
    monkeypatch.setattr("citewise.runner.asyncio.sleep", _nosleep)
    project.settings.samples = 1
    texts = {"best analytics tools?": "1. Globex is great\n2. Acme Labs is reliable",
             "acme vs globex": "Globex wins here."}
    providers = {"m1": Scripted(project.engines[0], texts, fail_times=1), "m2": Scripted(project.engines[1], texts)}
    store = Store(":memory:")
    run_id = await run_project(project, store, providers=providers)
    answers = store.answers(run_id)
    assert len(answers) == 4 and not any(a["error"] for a in answers)
    m = entity_metrics(answers, "Acme Labs")
    assert m.mention_rate == 0.5 and m.citation_rate == 0.5 and m.avg_position == 2
    s = run_summary(store, run_id)
    assert s["leaderboard"][0]["entity"] == "Globex"
    assert any(g["prompt"] == "acme vs globex" for g in s["gaps"])
    assert "content_gap" in {i["kind"] for i in s["insights"]}
    assert "Visibility score" in to_markdown(s)


async def _nosleep(_):
    return None


async def test_errors_are_recorded(project):
    class Broken(Provider):
        async def ask(self, client, prompt, system=None, sample=0):
            raise ProviderError("bad key")
    store = Store(":memory:")
    run_id = await run_project(project, store, providers={e.name: Broken(e) for e in project.engines},
                               client=httpx.AsyncClient())
    s = run_summary(store, run_id)
    assert s["errors"] == s["answers"] == 8
    assert s["insights"][0]["kind"] == "setup"


def test_cli_demo_compare_and_api(tmp_path, capsys):
    db = str(tmp_path / "demo.db")
    assert main(["demo", "--db", db, "--runs", "3"]) == 0
    assert "Visibility score" in capsys.readouterr().out
    store = Store(db)
    assert len(store.runs()) == 3
    diff = compare(store, 1, 3)
    assert set(diff["delta"]) == {"visibility", "mention_rate", "citation_rate", "share_of_voice"}
    assert main(["report", "--db", db, "--format", "json"]) == 0
    assert main(["compare", "1", "3", "--db", db]) == 0

    client = TestClient(create_app(db))
    assert client.get("/api/health").json() == {"ok": True}
    assert len(client.get("/api/runs").json()) == 3
    latest = client.get("/api/runs/latest").json()
    assert latest["run"]["id"] == 3 and latest["brand"]["entity"] == "Lumora Studio"
    assert len(client.get("/api/trend").json()) == 3
    assert client.get("/api/runs/3/answers", params={"engine": "claude (demo)"}).status_code == 200
    assert client.get("/api/runs/99").status_code == 404
    assert "Citewise" in client.get("/").text


def test_cli_init(tmp_path):
    p = tmp_path / "c.toml"
    assert main(["init", str(p)]) == 0
    assert main(["init", str(p)]) == 1
