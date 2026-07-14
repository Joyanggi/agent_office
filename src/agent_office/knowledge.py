from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .settings import Settings


NOTION_API_VERSION = "2026-03-11"


class KnowledgeError(RuntimeError):
    pass


def _plain_text(items: Any) -> str:
    if not isinstance(items, list):
        return ""
    return "".join(
        str(item.get("plain_text") or item.get("text", {}).get("content") or "")
        for item in items
        if isinstance(item, dict)
    )


class ObsidianVault:
    def __init__(self, path: Optional[Path], result_limit: int = 6):
        self.path = path
        self.result_limit = result_limit

    def _notes(self) -> List[Path]:
        if self.path is None or not self.path.is_dir():
            return []
        return [
            path
            for path in self.path.rglob("*.md")
            if ".obsidian" not in path.parts
            and not any(part.startswith(".") for part in path.relative_to(self.path).parts)
        ]

    def status(self) -> Dict[str, Any]:
        notes = self._notes()
        return {
            "state": "connected" if self.path and self.path.is_dir() else "not_configured",
            "path": str(self.path) if self.path else None,
            "note_count": len(notes),
            "writable": bool(self.path and self.path.is_dir()),
        }

    def search(self, query: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        notes = self._notes()
        limit = limit or self.result_limit
        terms = [term for term in re.split(r"\s+", query.lower().strip()) if term]
        matches: List[Dict[str, Any]] = []
        for path in notes:
            try:
                body = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            relative = path.relative_to(self.path) if self.path else path
            haystack = f"{relative}\n{body}".lower()
            score = sum(haystack.count(term) for term in terms) if terms else 0
            if terms and score == 0:
                continue
            title = next(
                (line.lstrip("# ").strip() for line in body.splitlines() if line.startswith("#")),
                path.stem,
            )
            snippet = re.sub(r"\s+", " ", body).strip()[:360]
            matches.append(
                {
                    "source": "obsidian",
                    "title": title,
                    "path": str(relative),
                    "snippet": snippet,
                    "score": score,
                    "modified_at": datetime.fromtimestamp(
                        path.stat().st_mtime, timezone.utc
                    ).isoformat(),
                }
            )
        matches.sort(key=lambda item: (item["score"], item["modified_at"]), reverse=True)
        return matches[:limit]


class NotionTasks:
    def __init__(self, token: str, database_id: str, workspace_id: str = ""):
        self.token = token
        self.database_id = database_id.replace("-", "")
        self.workspace_id = workspace_id
        self._data_source_id: Optional[str] = None

    def status(self) -> Dict[str, Any]:
        if not self.database_id:
            state = "not_configured"
        elif not self.token:
            state = "waiting_for_token"
        else:
            state = "configured"
        return {
            "state": state,
            "workspace_id": self.workspace_id or None,
            "database_id": self.database_id or None,
            "token_present": bool(self.token),
        }

    def _request(
        self, method: str, path: str, payload: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        if not self.token:
            raise KnowledgeError("Notion API 토큰이 아직 설정되지 않았습니다.")
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            f"https://api.notion.com{path}",
            method=method,
            data=data,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Notion-Version": NOTION_API_VERSION,
            },
        )
        try:
            with urlopen(request, timeout=10) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:600]
            raise KnowledgeError(f"Notion API 오류 {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise KnowledgeError(f"Notion 연결 실패: {exc}") from exc

    def _resolve_data_source_id(self) -> str:
        if self._data_source_id:
            return self._data_source_id
        if not self.database_id:
            raise KnowledgeError("Notion Tasks 데이터베이스 ID가 없습니다.")
        database = self._request("GET", f"/v1/databases/{self.database_id}")
        sources = database.get("data_sources") or []
        if not sources:
            raise KnowledgeError("Tasks 데이터베이스의 data source를 찾지 못했습니다.")
        self._data_source_id = str(sources[0]["id"])
        return self._data_source_id

    @staticmethod
    def _property_value(prop: Dict[str, Any]) -> Any:
        kind = prop.get("type")
        value = prop.get(kind, {}) if kind else None
        if kind in {"title", "rich_text"}:
            return _plain_text(value)
        if kind in {"select", "status"}:
            return value.get("name") if isinstance(value, dict) else None
        if kind == "date":
            return value.get("start") if isinstance(value, dict) else None
        if kind == "checkbox":
            return bool(value)
        return value

    def query(self, page_size: int = 50) -> List[Dict[str, Any]]:
        source_id = self._resolve_data_source_id()
        response = self._request(
            "POST",
            f"/v1/data_sources/{source_id}/query",
            {"page_size": min(100, max(1, page_size)), "result_type": "page"},
        )
        tasks: List[Dict[str, Any]] = []
        for page in response.get("results", []):
            if not isinstance(page, dict) or page.get("object") != "page":
                continue
            properties = {
                name: self._property_value(prop)
                for name, prop in (page.get("properties") or {}).items()
                if isinstance(prop, dict)
            }
            title = next(
                (
                    value
                    for name, value in properties.items()
                    if name in {"Name", "이름", "Task", "제목"} and value
                ),
                "제목 없는 작업",
            )
            tasks.append(
                {
                    "source": "notion",
                    "id": page.get("id"),
                    "title": title,
                    "url": page.get("url"),
                    "properties": properties,
                    "last_edited_time": page.get("last_edited_time"),
                }
            )
        return tasks

    def search(self, query: str, limit: int = 6) -> List[Dict[str, Any]]:
        terms = [term for term in re.split(r"\s+", query.lower().strip()) if term]
        matches = []
        for task in self.query():
            haystack = json.dumps(task, ensure_ascii=False).lower()
            score = sum(haystack.count(term) for term in terms) if terms else 1
            if not terms or score:
                matches.append({**task, "score": score})
        matches.sort(key=lambda item: item["score"], reverse=True)
        return matches[:limit]


class KnowledgeHub:
    def __init__(self, settings: Settings):
        self.obsidian = ObsidianVault(
            settings.obsidian_vault_path, settings.knowledge_result_limit
        )
        self.notion = NotionTasks(
            settings.notion_api_token,
            settings.notion_tasks_database_id,
            settings.notion_workspace_id,
        )
        self.result_limit = settings.knowledge_result_limit

    def status(self) -> Dict[str, Any]:
        return {
            "obsidian": self.obsidian.status(),
            "notion": self.notion.status(),
        }

    def search(self, query: str) -> Dict[str, Any]:
        results = self.obsidian.search(query, self.result_limit)
        notion_error = None
        if self.notion.token and self.notion.database_id:
            try:
                results.extend(self.notion.search(query, self.result_limit))
            except KnowledgeError as exc:
                notion_error = str(exc)
        return {"query": query, "results": results, "notion_error": notion_error}

    def context(self, query: str) -> str:
        search = self.search(query)
        lines = []
        for item in search["results"][: self.result_limit]:
            if item["source"] == "obsidian":
                lines.append(
                    f"[Obsidian: {item['path']}] {item['title']} — {item['snippet']}"
                )
            else:
                lines.append(
                    f"[Notion Task: {item['id']}] {item['title']} — "
                    f"{json.dumps(item['properties'], ensure_ascii=False)}"
                )
        return "\n".join(lines)[:6000]
