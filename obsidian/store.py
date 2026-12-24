"""SQLite persistence for analyses and background jobs."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Iterator

from . import config
from .util import now_iso


SCHEMA = """
CREATE TABLE IF NOT EXISTS analyses (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    input_query TEXT,
    input_type TEXT,
    channel_title TEXT,
    focal_title TEXT,
    focal_id TEXT,
    verdict TEXT,
    demand_score INTEGER,
    opportunity_score INTEGER,
    confidence_score INTEGER,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_analyses_created ON analyses(created_at DESC);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status TEXT NOT NULL,
    stage TEXT,
    progress INTEGER DEFAULT 0,
    query TEXT NOT NULL,
    analysis_id TEXT,
    error TEXT,
    competitor_limit INTEGER DEFAULT 20
);
CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at DESC);
"""


class Store:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else config.db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=20)
        conn.row_factory = sqlite3.Row
        return conn

    @contextlib.contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        """Commit on success, roll back on error and always close the handle.

        Closing matters on Windows: an open sqlite handle keeps the database
        file locked after the call returns.
        """
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init(self) -> None:
        with self._db() as conn:
            conn.executescript(SCHEMA)

    # ---- analyses ----------------------------------------------------------------------

    def save_analysis(self, analysis: dict[str, Any]) -> str:
        v = analysis.get("verdict", {})
        with self._db() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO analyses
                (id, created_at, input_query, input_type, channel_title, focal_title, focal_id, verdict,
                 demand_score, opportunity_score, confidence_score, payload)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis["id"],
                    analysis.get("created_at") or now_iso(),
                    analysis.get("input", {}).get("query", ""),
                    analysis.get("input", {}).get("resolved_type", ""),
                    analysis.get("channel", {}).get("title", ""),
                    analysis.get("focal", {}).get("title", ""),
                    analysis.get("focal", {}).get("id", ""),
                    v.get("code", ""),
                    int(v.get("demand_score") or 0),
                    int(v.get("opportunity_score") or 0),
                    int(v.get("confidence_score") or 0),
                    json.dumps(analysis, ensure_ascii=False),
                ),
            )
        return analysis["id"]

    def list_analyses(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._db() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, input_query, input_type, channel_title, focal_title, verdict,
                       demand_score, opportunity_score, confidence_score
                FROM analyses ORDER BY created_at DESC, rowid DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["code"] = item.pop("verdict", "")
            out.append(item)
        return out

    def get_analysis(self, analysis_id: str) -> dict[str, Any] | None:
        with self._db() as conn:
            row = conn.execute("SELECT payload FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
        if not row:
            return None
        try:
            return json.loads(row["payload"])
        except json.JSONDecodeError:
            return None

    def delete_analysis(self, analysis_id: str) -> bool:
        with self._db() as conn:
            cur = conn.execute("DELETE FROM analyses WHERE id = ?", (analysis_id,))
            return cur.rowcount > 0

    def stats(self) -> dict[str, Any]:
        with self._db() as conn:
            rows = conn.execute(
                "SELECT verdict, COUNT(*) AS n, AVG(demand_score) AS d, AVG(opportunity_score) AS o, AVG(confidence_score) AS c FROM analyses GROUP BY verdict"
            ).fetchall()
        counts = {"GO": 0, "WATCH": 0, "NO-GO": 0}
        for r in rows:
            if r["verdict"] in counts:
                counts[r["verdict"]] = r["n"]
        total = sum(counts.values())
        recent = self.list_analyses(limit=8)
        return {"total": total, "counts": counts, "recent": recent}

    # ---- jobs --------------------------------------------------------------------------

    def create_job(self, query: str, competitor_limit: int = 20) -> dict[str, Any]:
        job_id = "job_" + uuid.uuid4().hex[:10]
        ts = now_iso()
        with self._db() as conn:
            conn.execute(
                "INSERT INTO jobs (id, created_at, updated_at, status, stage, progress, query, competitor_limit) VALUES (?, ?, ?, 'queued', 'Queued', 0, ?, ?)",
                (job_id, ts, ts, query, competitor_limit),
            )
        return self.get_job(job_id) or {}

    def update_job(self, job_id: str, **fields: Any) -> None:
        allowed = {"status", "stage", "progress", "analysis_id", "error"}
        sets, vals = [], []
        for k, v in fields.items():
            if k in allowed:
                sets.append(f"{k} = ?")
                vals.append(v)
        if not sets:
            return
        sets.append("updated_at = ?")
        vals.append(now_iso())
        vals.append(job_id)
        with self._db() as conn:
            conn.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id = ?", vals)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._db() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None

    def list_jobs(self, limit: int = 15) -> list[dict[str, Any]]:
        with self._db() as conn:
            rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def fail_stale_jobs(self) -> int:
        with self._db() as conn:
            cur = conn.execute(
                "UPDATE jobs SET status = 'error', stage = 'Interrupted', updated_at = ?, error = 'Server restarted before this job finished.' WHERE status IN ('queued', 'running')",
                (now_iso(),),
            )
            return cur.rowcount
