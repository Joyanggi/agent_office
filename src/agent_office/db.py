from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .models import Project, Task, TaskStatus


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def initialize(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    path TEXT NOT NULL UNIQUE,
                    default_branch TEXT NOT NULL,
                    build_commands TEXT NOT NULL DEFAULT '[]',
                    test_commands TEXT NOT NULL DEFAULT '[]',
                    allowed_paths TEXT NOT NULL DEFAULT '["."]',
                    read_only INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    project_id TEXT REFERENCES projects(id),
                    title TEXT NOT NULL,
                    request TEXT NOT NULL,
                    status TEXT NOT NULL,
                    risk TEXT NOT NULL,
                    plan TEXT,
                    result TEXT,
                    worktree_path TEXT,
                    branch_name TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT REFERENCES tasks(id),
                    agent_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    message TEXT NOT NULL,
                    metadata TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL REFERENCES tasks(id),
                    action TEXT NOT NULL,
                    status TEXT NOT NULL,
                    requested_at TEXT NOT NULL,
                    resolved_at TEXT,
                    resolved_by TEXT
                );

                CREATE TABLE IF NOT EXISTS agent_state (
                    agent_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    current_task_id TEXT,
                    location TEXT NOT NULL,
                    last_message TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS schedules (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    project_id TEXT REFERENCES projects(id),
                    request TEXT NOT NULL,
                    interval_minutes INTEGER NOT NULL,
                    next_run_at TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS model_usage (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    input_tokens INTEGER NOT NULL DEFAULT 0,
                    output_tokens INTEGER NOT NULL DEFAULT 0,
                    cache_read_tokens INTEGER NOT NULL DEFAULT 0,
                    cache_write_tokens INTEGER NOT NULL DEFAULT 0,
                    cost_usd REAL NOT NULL DEFAULT 0,
                    source TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS quota_snapshots (
                    provider TEXT NOT NULL,
                    window TEXT NOT NULL,
                    percent_used REAL NOT NULL,
                    reset_at TEXT,
                    recommended_percent REAL,
                    source TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (provider, window)
                );
                """
            )

    @staticmethod
    def _loads(value: Optional[str], default: Any) -> Any:
        return json.loads(value) if value else default

    def register_project(self, project: Project) -> Project:
        created_at = project.created_at or utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (
                    id, name, path, default_branch, build_commands,
                    test_commands, allowed_paths, read_only, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(path) DO UPDATE SET
                    name = excluded.name,
                    default_branch = excluded.default_branch,
                    build_commands = excluded.build_commands,
                    test_commands = excluded.test_commands,
                    allowed_paths = excluded.allowed_paths,
                    read_only = excluded.read_only
                """,
                (
                    project.id,
                    project.name,
                    project.path,
                    project.default_branch,
                    json.dumps(project.build_commands, ensure_ascii=False),
                    json.dumps(project.test_commands, ensure_ascii=False),
                    json.dumps(project.allowed_paths, ensure_ascii=False),
                    int(project.read_only),
                    created_at,
                ),
            )
        return self.get_project_by_path(project.path)  # type: ignore[return-value]

    def _project_from_row(self, row: sqlite3.Row) -> Project:
        return Project(
            id=row["id"],
            name=row["name"],
            path=row["path"],
            default_branch=row["default_branch"],
            build_commands=self._loads(row["build_commands"], []),
            test_commands=self._loads(row["test_commands"], []),
            allowed_paths=self._loads(row["allowed_paths"], ["."]),
            read_only=bool(row["read_only"]),
            created_at=row["created_at"],
        )

    def list_projects(self) -> List[Project]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY name").fetchall()
        return [self._project_from_row(row) for row in rows]

    def get_project(self, project_id: str) -> Optional[Project]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
        return self._project_from_row(row) if row else None

    def get_project_by_path(self, path: str) -> Optional[Project]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE path = ?", (path,)
            ).fetchone()
        return self._project_from_row(row) if row else None

    def create_task(
        self,
        title: str,
        request: str,
        project_id: Optional[str],
        risk: str,
    ) -> Task:
        task_id = str(uuid.uuid4())
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO tasks (
                    id, project_id, title, request, status, risk,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    project_id,
                    title,
                    request,
                    TaskStatus.QUEUED.value,
                    risk,
                    now,
                    now,
                ),
            )
        return self.get_task(task_id)  # type: ignore[return-value]

    def _task_from_row(self, row: sqlite3.Row) -> Task:
        return Task(
            id=row["id"],
            project_id=row["project_id"],
            title=row["title"],
            request=row["request"],
            status=row["status"],
            risk=row["risk"],
            plan=self._loads(row["plan"], None),
            result=self._loads(row["result"], None),
            worktree_path=row["worktree_path"],
            branch_name=row["branch_name"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def get_task(self, task_id: str) -> Optional[Task]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return self._task_from_row(row) if row else None

    def list_tasks(self, limit: int = 50) -> List[Task]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._task_from_row(row) for row in rows]

    def update_task(self, task_id: str, **fields: Any) -> Optional[Task]:
        allowed = {
            "status",
            "plan",
            "result",
            "worktree_path",
            "branch_name",
        }
        updates: List[str] = []
        values: List[Any] = []
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key in {"plan", "result"} and value is not None:
                value = json.dumps(value, ensure_ascii=False)
            updates.append(f"{key} = ?")
            values.append(value)
        if not updates:
            return self.get_task(task_id)
        updates.append("updated_at = ?")
        values.append(utc_now())
        values.append(task_id)
        with self.connect() as conn:
            conn.execute(
                f"UPDATE tasks SET {', '.join(updates)} WHERE id = ?", values
            )
        return self.get_task(task_id)

    def add_event(
        self,
        task_id: Optional[str],
        agent_id: str,
        kind: str,
        message: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        created_at = utc_now()
        payload = metadata or {}
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO events (
                    task_id, agent_id, kind, message, metadata, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    agent_id,
                    kind,
                    message,
                    json.dumps(payload, ensure_ascii=False),
                    created_at,
                ),
            )
            event_id = int(cursor.lastrowid)
        return {
            "id": event_id,
            "task_id": task_id,
            "agent_id": agent_id,
            "kind": kind,
            "message": message,
            "metadata": payload,
            "created_at": created_at,
        }

    def list_events(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            {
                "id": row["id"],
                "task_id": row["task_id"],
                "agent_id": row["agent_id"],
                "kind": row["kind"],
                "message": row["message"],
                "metadata": self._loads(row["metadata"], {}),
                "created_at": row["created_at"],
            }
            for row in reversed(rows)
        ]

    def set_agent_state(
        self,
        agent_id: str,
        status: str,
        current_task_id: Optional[str],
        location: str,
        last_message: str,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_state (
                    agent_id, status, current_task_id, location,
                    last_message, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(agent_id) DO UPDATE SET
                    status = excluded.status,
                    current_task_id = excluded.current_task_id,
                    location = excluded.location,
                    last_message = excluded.last_message,
                    updated_at = excluded.updated_at
                """,
                (
                    agent_id,
                    status,
                    current_task_id,
                    location,
                    last_message,
                    utc_now(),
                ),
            )

    def list_agent_states(self) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM agent_state ORDER BY agent_id").fetchall()
        return [dict(row) for row in rows]

    def request_approval(self, task_id: str, action: str) -> Dict[str, Any]:
        approval_id = str(uuid.uuid4())
        requested_at = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO approvals (
                    id, task_id, action, status, requested_at
                ) VALUES (?, ?, ?, 'pending', ?)
                """,
                (approval_id, task_id, action, requested_at),
            )
        return {
            "id": approval_id,
            "task_id": task_id,
            "action": action,
            "status": "pending",
            "requested_at": requested_at,
        }

    def list_approvals(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        query = "SELECT * FROM approvals"
        values: Iterable[Any] = ()
        if status:
            query += " WHERE status = ?"
            values = (status,)
        query += " ORDER BY requested_at DESC"
        with self.connect() as conn:
            rows = conn.execute(query, tuple(values)).fetchall()
        return [dict(row) for row in rows]

    def resolve_approval(
        self, approval_id: str, decision: str, resolved_by: str
    ) -> Optional[Dict[str, Any]]:
        if decision not in {"approved", "rejected"}:
            raise ValueError("decision must be approved or rejected")
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE approvals
                SET status = ?, resolved_at = ?, resolved_by = ?
                WHERE id = ? AND status = 'pending'
                """,
                (decision, utc_now(), resolved_by, approval_id),
            )
            row = conn.execute(
                "SELECT * FROM approvals WHERE id = ?", (approval_id,)
            ).fetchone()
        return dict(row) if row else None

    def create_schedule(
        self,
        name: str,
        request: str,
        interval_minutes: int,
        project_id: Optional[str] = None,
        start_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        if interval_minutes < 1:
            raise ValueError("interval_minutes must be at least 1")
        schedule_id = str(uuid.uuid4())
        created_at = utc_now()
        next_run_at = start_at or created_at
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO schedules (
                    id, name, project_id, request, interval_minutes,
                    next_run_at, enabled, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    schedule_id,
                    name,
                    project_id,
                    request,
                    interval_minutes,
                    next_run_at,
                    created_at,
                ),
            )
        return self.get_schedule(schedule_id)  # type: ignore[return-value]

    def get_schedule(self, schedule_id: str) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM schedules WHERE id = ?", (schedule_id,)
            ).fetchone()
        if not row:
            return None
        value = dict(row)
        value["enabled"] = bool(value["enabled"])
        return value

    def list_schedules(self) -> List[Dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM schedules ORDER BY created_at DESC"
            ).fetchall()
        values = []
        for row in rows:
            value = dict(row)
            value["enabled"] = bool(value["enabled"])
            values.append(value)
        return values

    def list_due_schedules(self, now: Optional[str] = None) -> List[Dict[str, Any]]:
        current = now or utc_now()
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM schedules
                WHERE enabled = 1 AND next_run_at <= ?
                ORDER BY next_run_at
                """,
                (current,),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_schedule_ran(self, schedule_id: str, interval_minutes: int) -> None:
        next_run = datetime.now(timezone.utc) + timedelta(minutes=interval_minutes)
        with self.connect() as conn:
            conn.execute(
                "UPDATE schedules SET next_run_at = ? WHERE id = ?",
                (next_run.isoformat(), schedule_id),
            )

    def set_schedule_enabled(self, schedule_id: str, enabled: bool) -> Optional[Dict[str, Any]]:
        with self.connect() as conn:
            conn.execute(
                "UPDATE schedules SET enabled = ? WHERE id = ?",
                (int(enabled), schedule_id),
            )
        return self.get_schedule(schedule_id)

    def record_model_usage(
        self,
        provider: str,
        agent_id: str,
        usage: Dict[str, Any],
        source: str = "cli",
    ) -> None:
        if not usage:
            return
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO model_usage (
                    provider, agent_id, input_tokens, output_tokens,
                    cache_read_tokens, cache_write_tokens, cost_usd,
                    source, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    provider,
                    agent_id,
                    int(usage.get("input_tokens", 0) or 0),
                    int(usage.get("output_tokens", 0) or 0),
                    int(usage.get("cache_read_tokens", 0) or 0),
                    int(usage.get("cache_write_tokens", 0) or 0),
                    float(usage.get("cost_usd", 0) or 0),
                    source,
                    utc_now(),
                ),
            )

    def usage_summary(self) -> Dict[str, Any]:
        today = datetime.now(timezone.utc).date().isoformat()
        with self.connect() as conn:
            totals = conn.execute(
                """
                SELECT
                    COUNT(*) AS calls,
                    COALESCE(SUM(input_tokens), 0) AS input_tokens,
                    COALESCE(SUM(output_tokens), 0) AS output_tokens,
                    COALESCE(SUM(cache_read_tokens), 0) AS cache_read_tokens,
                    COALESCE(SUM(cache_write_tokens), 0) AS cache_write_tokens,
                    COALESCE(SUM(cost_usd), 0) AS cost_usd
                FROM model_usage
                WHERE substr(created_at, 1, 10) = ?
                """,
                (today,),
            ).fetchone()
            by_agent = conn.execute(
                """
                SELECT agent_id, provider, COUNT(*) AS calls,
                       COALESCE(SUM(input_tokens + output_tokens), 0) AS tokens
                FROM model_usage
                WHERE substr(created_at, 1, 10) = ?
                GROUP BY agent_id, provider
                ORDER BY tokens DESC, calls DESC
                """,
                (today,),
            ).fetchall()
            quotas = conn.execute(
                "SELECT * FROM quota_snapshots ORDER BY provider, window"
            ).fetchall()
        return {
            "today": dict(totals) if totals else {},
            "by_agent": [dict(row) for row in by_agent],
            "quotas": [dict(row) for row in quotas],
        }

    def record_quota_snapshot(
        self,
        provider: str,
        window: str,
        percent_used: float,
        reset_at: Optional[str],
        recommended_percent: Optional[float],
        source: str,
    ) -> Dict[str, Any]:
        updated_at = utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO quota_snapshots (
                    provider, window, percent_used, reset_at,
                    recommended_percent, source, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(provider, window) DO UPDATE SET
                    percent_used = excluded.percent_used,
                    reset_at = excluded.reset_at,
                    recommended_percent = excluded.recommended_percent,
                    source = excluded.source,
                    updated_at = excluded.updated_at
                """,
                (
                    provider,
                    window,
                    max(0.0, min(100.0, float(percent_used))),
                    reset_at,
                    recommended_percent,
                    source,
                    updated_at,
                ),
            )
            row = conn.execute(
                "SELECT * FROM quota_snapshots WHERE provider = ? AND window = ?",
                (provider, window),
            ).fetchone()
        return dict(row)  # type: ignore[arg-type]
