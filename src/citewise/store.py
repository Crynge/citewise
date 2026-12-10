"""SQLite storage for runs, answers, mentions and citations."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .extract import Analysis

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project TEXT NOT NULL,
  brand TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  config_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS answers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  engine TEXT NOT NULL,
  model TEXT,
  prompt TEXT NOT NULL,
  topic TEXT NOT NULL DEFAULT 'general',
  sample INTEGER NOT NULL DEFAULT 0,
  text TEXT,
  latency_ms INTEGER,
  error TEXT,
  list_length INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS mentions (
  answer_id INTEGER NOT NULL REFERENCES answers(id) ON DELETE CASCADE,
  entity TEXT NOT NULL,
  is_brand INTEGER NOT NULL,
  count INTEGER NOT NULL,
  position INTEGER NOT NULL,
  list_rank INTEGER,
  sentiment REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS citations (
  answer_id INTEGER NOT NULL REFERENCES answers(id) ON DELETE CASCADE,
  url TEXT NOT NULL,
  domain TEXT NOT NULL,
  title TEXT,
  entity TEXT
);
CREATE INDEX IF NOT EXISTS idx_answers_run ON answers(run_id);
CREATE INDEX IF NOT EXISTS idx_mentions_answer ON mentions(answer_id);
CREATE INDEX IF NOT EXISTS idx_citations_answer ON citations(answer_id);
"""


@dataclass(slots=True)
class RunInfo:
    id: int
    project: str
    brand: str
    started_at: str
    finished_at: str | None
    config: dict


class Store:
    def __init__(self, path: str | Path = "citewise.db"):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    @contextmanager
    def tx(self):
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    @staticmethod
    def now() -> str:
        return datetime.now(UTC).isoformat(timespec="seconds")

    def start_run(self, project: str, brand: str, config: dict, started_at: str | None = None) -> int:
        with self.tx() as c:
            cur = c.execute("INSERT INTO runs (project, brand, started_at, config_json) VALUES (?, ?, ?, ?)",
                            (project, brand, started_at or self.now(), json.dumps(config)))
            return int(cur.lastrowid)

    def finish_run(self, run_id: int, finished_at: str | None = None) -> None:
        with self.tx() as c:
            c.execute("UPDATE runs SET finished_at = ? WHERE id = ?", (finished_at or self.now(), run_id))

    def add_answer(self, run_id: int, *, engine: str, model: str | None, prompt: str, topic: str,
                   sample: int, text: str | None, latency_ms: int | None, error: str | None,
                   analysis: Analysis | None) -> int:
        with self.tx() as c:
            cur = c.execute(
                "INSERT INTO answers (run_id, engine, model, prompt, topic, sample, text, latency_ms, error,"
                " list_length) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (run_id, engine, model, prompt, topic, sample, text, latency_ms, error,
                 analysis.list_length if analysis else 0))
            answer_id = int(cur.lastrowid)
            if analysis:
                c.executemany(
                    "INSERT INTO mentions (answer_id, entity, is_brand, count, position, list_rank, sentiment)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [(answer_id, m.entity, int(m.is_brand), m.count, m.position, m.list_rank, m.sentiment)
                     for m in analysis.mentions.values()])
                c.executemany(
                    "INSERT INTO citations (answer_id, url, domain, title, entity) VALUES (?, ?, ?, ?, ?)",
                    [(answer_id, s.url, s.domain, s.title, s.entity) for s in analysis.citations])
            return answer_id

    def runs(self, project: str | None = None) -> list[RunInfo]:
        sql = "SELECT * FROM runs"
        args: tuple = ()
        if project:
            sql += " WHERE project = ?"
            args = (project,)
        sql += " ORDER BY id"
        return [RunInfo(r["id"], r["project"], r["brand"], r["started_at"], r["finished_at"],
                        json.loads(r["config_json"])) for r in self.conn.execute(sql, args)]

    def run(self, run_id: int) -> RunInfo | None:
        r = self.conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        if not r:
            return None
        return RunInfo(r["id"], r["project"], r["brand"], r["started_at"], r["finished_at"],
                       json.loads(r["config_json"]))

    def latest_run(self, project: str | None = None) -> RunInfo | None:
        runs = self.runs(project)
        return runs[-1] if runs else None

    def answers(self, run_id: int) -> list[dict]:
        rows = [dict(r) for r in self.conn.execute(
            "SELECT * FROM answers WHERE run_id = ? ORDER BY id", (run_id,))]
        if not rows:
            return rows
        ids = [r["id"] for r in rows]
        marks = ",".join("?" * len(ids))
        mentions: dict[int, list[dict]] = {i: [] for i in ids}
        for m in self.conn.execute(f"SELECT * FROM mentions WHERE answer_id IN ({marks})", ids):
            mentions[m["answer_id"]].append(dict(m))
        cites: dict[int, list[dict]] = {i: [] for i in ids}
        for c in self.conn.execute(f"SELECT * FROM citations WHERE answer_id IN ({marks})", ids):
            cites[c["answer_id"]].append(dict(c))
        for r in rows:
            r["mentions"] = mentions[r["id"]]
            r["citations"] = cites[r["id"]]
        return rows
