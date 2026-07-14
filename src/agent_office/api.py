from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent_runtime import AgentSessionRegistry
from .db import Database
from .discord_bot import DiscordOffice
from .events import EventBroker, seed_idle_agents
from .knowledge import KnowledgeHub
from .model_config import (
    ModelConfigError,
    model_catalog,
    model_label,
    persist_agent_model,
)
from .orchestrator import Orchestrator
from .projects import ProjectError, ProjectRegistry
from .providers import ProviderBundle
from .settings import ROOT, Settings


class ProjectCreate(BaseModel):
    path: str
    name: Optional[str] = None


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    request: str = Field(min_length=1, max_length=12000)
    project_id: Optional[str] = None
    risk: Optional[Literal["read", "write"]] = None


class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    resolved_by: str = "dashboard"


class ScheduleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    request: str = Field(min_length=1, max_length=12000)
    interval_minutes: int = Field(ge=1, le=525600)
    project_id: Optional[str] = None
    start_at: Optional[str] = None


class ScheduleToggle(BaseModel):
    enabled: bool


class AgentMessage(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class AgentModelUpdate(BaseModel):
    model: str = Field(min_length=1, max_length=80)


class QuotaSnapshot(BaseModel):
    provider: Literal["claude", "codex"]
    window: Literal["5h", "weekly"]
    percent_used: float = Field(ge=0, le=100)
    reset_at: Optional[str] = None
    recommended_percent: Optional[float] = Field(default=None, ge=0, le=100)
    source: str = Field(default="manual", min_length=1, max_length=80)


def load_agents(root: Path = ROOT) -> list:
    return json.loads((root / "config" / "agents.json").read_text(encoding="utf-8"))


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or Settings.load()
    db = Database(settings.database_path)
    broker = EventBroker(db)
    agents = load_agents(settings.root)
    sessions = AgentSessionRegistry(settings, agents)
    providers = ProviderBundle(settings, agents, sessions)
    knowledge = KnowledgeHub(settings)
    orchestrator = Orchestrator(
        settings, db, broker, providers, agents, knowledge=knowledge
    )
    registry = ProjectRegistry(db)
    discord_office = DiscordOffice(
        settings, db, broker, orchestrator, agents
    )
    model_change_lock = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await seed_idle_agents(db, agents)
        await sessions.start()
        await orchestrator.start()
        await discord_office.start()
        await broker.publish(
            None,
            "system",
            "office_online",
            f"{settings.office_name}가 온라인 상태입니다.",
            status="idle",
            location="server-room",
            metadata={
                "provider_mode": settings.provider_mode,
                "model_execution": settings.allow_model_execution,
            },
        )
        try:
            yield
        finally:
            await discord_office.stop()
            await orchestrator.stop()
            await sessions.stop()

    app = FastAPI(title="Agent Office", version="0.5.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.db = db
    app.state.broker = broker
    app.state.orchestrator = orchestrator
    app.state.registry = registry
    app.state.sessions = sessions
    app.state.knowledge = knowledge

    static_dir = settings.root / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/")
    async def index():
        return FileResponse(static_dir / "index.html")

    @app.get("/api/health")
    async def health():
        runtime = {
            **sessions.snapshot(),
            **providers.runtime_snapshot(),
            **orchestrator.runtime_snapshot(),
        }
        return {
            "status": "ok",
            "office": settings.office_name,
            "provider_mode": settings.provider_mode,
            "model_execution": settings.allow_model_execution,
            "runtime": runtime,
            "discord_enabled": discord_office.enabled,
            "discord": discord_office.runtime_snapshot(),
            "knowledge": knowledge.status(),
        }

    @app.get("/api/office")
    async def office():
        visible_actor_ids = {agent["id"] for agent in agents} | {"qa", "archive"}
        runtime = {
            **sessions.snapshot(),
            **providers.runtime_snapshot(),
            **orchestrator.runtime_snapshot(),
        }
        return {
            "office": settings.office_name,
            "provider_mode": settings.provider_mode,
            "model_execution": settings.allow_model_execution,
            "runtime": runtime,
            "agents": agents,
            "agent_states": [
                state
                for state in db.list_agent_states()
                if state["agent_id"] in visible_actor_ids
            ],
            "projects": [project.to_dict() for project in db.list_projects()],
            "tasks": [task.to_dict() for task in db.list_tasks()],
            "events": [
                event
                for event in db.list_events(120)
                if event["agent_id"] in visible_actor_ids
            ],
            "approvals": db.list_approvals("pending"),
            "schedules": db.list_schedules(),
            "usage": db.usage_summary(),
            "knowledge": knowledge.status(),
            "models": model_catalog(agents),
        }

    @app.get("/api/models")
    async def models():
        return model_catalog(agents)

    @app.patch("/api/agents/{agent_id}/model")
    async def update_agent_model(agent_id: str, payload: AgentModelUpdate):
        async with model_change_lock:
            active = providers.runtime_snapshot().get("jobs", [])
            if any(str(job.get("agent_id")) == agent_id for job in active):
                raise HTTPException(
                    status_code=409,
                    detail="이 에이전트가 모델 작업 중입니다. 완료 후 다시 변경하세요.",
                )
            before = next(
                (item for item in agents if str(item.get("id")) == agent_id),
                None,
            )
            if before is None:
                raise HTTPException(status_code=404, detail="에이전트를 찾지 못했습니다.")
            previous_model = str(before.get("model") or "default")
            try:
                agent = persist_agent_model(
                    settings.root,
                    agents,
                    agent_id,
                    payload.model,
                )
            except ModelConfigError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            restarted = None
            if previous_model != payload.model:
                restarted = await sessions.restart_resident(agent_id)
                label = model_label(
                    str(agent.get("provider") or "claude"),
                    payload.model,
                    agents,
                )
                await broker.publish(
                    None,
                    "system",
                    "agent_model_changed",
                    f"{agent['name']}의 모델을 {label}(으)로 변경했습니다.",
                    status="idle",
                    location="server-room",
                    metadata={
                        "target_agent": agent_id,
                        "provider": agent.get("provider"),
                        "model": payload.model,
                        "resident_restarted": restarted,
                        "discord_silent": True,
                    },
                )
            return {
                "agent": agent,
                "changed": previous_model != payload.model,
                "resident_restarted": restarted,
                "models": model_catalog(agents),
            }

    @app.get("/api/knowledge/status")
    async def knowledge_status():
        return await asyncio.to_thread(knowledge.status)

    @app.get("/api/knowledge/search")
    async def knowledge_search(query: str = ""):
        return await asyncio.to_thread(knowledge.search, query)

    @app.post("/api/projects")
    async def create_project(payload: ProjectCreate):
        try:
            project = await registry.register(payload.path, payload.name)
        except ProjectError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        await broker.publish(
            None,
            "pm",
            "project_registered",
            f"새 프로젝트 ‘{project.name}’을 사무실에 등록했습니다.",
            status="idle",
            location="pm-desk",
            metadata={"project": project.to_dict()},
        )
        return project.to_dict()

    @app.post("/api/tasks")
    async def create_task(payload: TaskCreate):
        try:
            task = await orchestrator.submit(
                payload.title,
                payload.request,
                payload.project_id,
                payload.risk,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return task.to_dict()

    @app.post("/api/agents/{agent_id}/messages")
    async def message_agent(agent_id: str, payload: AgentMessage):
        agent = next((item for item in agents if item["id"] == agent_id), None)
        if agent is None:
            raise HTTPException(status_code=404, detail="에이전트를 찾지 못했습니다.")
        return await orchestrator.direct_message(agent_id, payload.message)

    @app.post("/api/usage/quota")
    async def record_quota(payload: QuotaSnapshot):
        snapshot = db.record_quota_snapshot(
            payload.provider,
            payload.window,
            payload.percent_used,
            payload.reset_at,
            payload.recommended_percent,
            payload.source,
        )
        pace = payload.recommended_percent
        if pace is not None and payload.percent_used > pace + 10:
            await broker.publish(
                None,
                "finance",
                "quota_pace_warning",
                f"{payload.provider.title()} {payload.window} 사용량이 권장 페이스보다 {payload.percent_used - pace:.1f}%p 빠릅니다.",
                status="working",
                location="finance-desk",
                metadata={"quota": snapshot, "handoff_to": "system"},
            )
        return snapshot

    @app.post("/api/approvals/{approval_id}")
    async def decide_approval(approval_id: str, payload: ApprovalDecision):
        try:
            return await orchestrator.resolve_approval(
                approval_id, payload.decision, payload.resolved_by
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/schedules")
    async def create_schedule(payload: ScheduleCreate):
        if payload.project_id and db.get_project(payload.project_id) is None:
            raise HTTPException(status_code=400, detail="등록되지 않은 프로젝트입니다.")
        try:
            schedule = db.create_schedule(
                payload.name,
                payload.request,
                payload.interval_minutes,
                payload.project_id,
                payload.start_at,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        await broker.publish(
            None,
            "system",
            "schedule_created",
            f"정기 업무 ‘{payload.name}’을 등록했습니다.",
            status="idle",
            location="server-room",
            metadata={"schedule": schedule},
        )
        return schedule

    @app.post("/api/schedules/{schedule_id}/enabled")
    async def toggle_schedule(schedule_id: str, payload: ScheduleToggle):
        schedule = db.set_schedule_enabled(schedule_id, payload.enabled)
        if schedule is None:
            raise HTTPException(status_code=404, detail="일정을 찾지 못했습니다.")
        return schedule

    @app.websocket("/ws/events")
    async def events_socket(websocket: WebSocket):
        await websocket.accept()
        queue = broker.subscribe()
        try:
            while True:
                event_task = asyncio.create_task(queue.get())
                receive_task = asyncio.create_task(websocket.receive())
                done, pending = await asyncio.wait(
                    {event_task, receive_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                for pending_task in pending:
                    pending_task.cancel()
                await asyncio.gather(*pending, return_exceptions=True)
                if receive_task in done:
                    message = receive_task.result()
                    if message.get("type") == "websocket.disconnect":
                        break
                if event_task in done:
                    await websocket.send_json(event_task.result())
        except (WebSocketDisconnect, asyncio.CancelledError):
            pass
        finally:
            broker.unsubscribe(queue)

    return app


app = create_app()
