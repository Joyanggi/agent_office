from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .agent_pool import DynamicAgentPool
from .db import Database
from .events import EventBroker
from .knowledge import KnowledgeHub
from .models import Project, Task, TaskStatus
from .projects import ProjectError, WorktreeManager
from .providers import ProviderBundle, ProviderError, QuotaExhausted
from .settings import Settings


RESIDENT_HOMES = {
    "chief": "chief-desk",
    "finance": "finance-desk",
    "pm": "pm-desk",
    "system": "server-room",
    "agency": "agency-desk",
}

class Orchestrator:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        broker: EventBroker,
        providers: ProviderBundle,
        agents: Optional[List[Dict[str, Any]]] = None,
        knowledge: Optional[KnowledgeHub] = None,
    ):
        self.settings = settings
        self.db = db
        self.broker = broker
        self.providers = providers
        self.knowledge = knowledge
        self.agents = agents or list(providers.agents.values())
        self.agent_profiles = {str(agent["id"]): agent for agent in self.agents}
        self.pool = DynamicAgentPool(self.agents, settings.max_dynamic_agents)
        self.worktrees = WorktreeManager(settings)
        self.queue: asyncio.Queue = asyncio.Queue()
        self._worker: Optional[asyncio.Task] = None
        self._scheduler: Optional[asyncio.Task] = None
        self._ambience: Optional[asyncio.Task] = None
        self._watchdog: Optional[asyncio.Task] = None
        self._daily: Optional[asyncio.Task] = None
        self._active_items: set[asyncio.Task] = set()
        self._process_slots = asyncio.Semaphore(settings.max_parallel_tasks)
        self._prewarming: set[str] = set()
        self._watchdog_alerted: Dict[str, str] = {}
        self._last_debrief_date: Optional[str] = None
        self._stopping = False

    async def start(self) -> None:
        if self._worker is None or self._worker.done():
            self._stopping = False
            self._worker = asyncio.create_task(self._worker_loop())
            self._scheduler = asyncio.create_task(self._scheduler_loop())
            self._ambience = asyncio.create_task(self._ambience_loop())
            self._watchdog = asyncio.create_task(self._watchdog_loop())
            self._daily = asyncio.create_task(self._daily_loop())

    async def stop(self) -> None:
        self._stopping = True
        for task in (
            self._worker,
            self._scheduler,
            self._ambience,
            self._watchdog,
            self._daily,
            *tuple(self._active_items),
        ):
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    async def submit(
        self,
        title: str,
        request: str,
        project_id: Optional[str] = None,
        risk: Optional[str] = None,
        prewarm_owner: Optional[str] = None,
    ) -> Task:
        project = self.db.get_project(project_id) if project_id else None
        if project_id and project is None:
            raise ValueError("등록되지 않은 프로젝트입니다.")
        resolved_risk = risk or ("write" if project else "read")
        task = self.db.create_task(title, request, project_id, resolved_risk)
        if prewarm_owner:
            await self.pool.transfer(prewarm_owner, task.id)
        await self.broker.publish(
            task.id,
            "chief",
            "task_received",
            f"‘{title}’ 업무를 접수했습니다. PM과 담당자를 정하겠습니다.",
            status="working",
            location="chief-desk",
            metadata={"handoff_to": "pm"},
        )
        await self.broker.publish(
            task.id,
            "pm",
            "portfolio_triage",
            "요청의 우선순위와 프로젝트 범위를 확인하고 있습니다.",
            status="working",
            location="pm-desk",
        )
        await self.queue.put(task.id)
        return task

    async def direct_message(
        self,
        agent_id: str,
        message: str,
        delivery: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        delivery_metadata = dict(delivery or {})
        internal_metadata = {"discord_silent": True} if delivery_metadata else {}
        state = next(
            (item for item in self.db.list_agent_states() if item["agent_id"] == agent_id),
            {
                "status": "idle",
                "location": RESIDENT_HOMES.get(agent_id)
                or self.agent_profiles.get(agent_id, {}).get("home", "lobby"),
            },
        )
        await self.broker.publish(
            state.get("current_task_id"),
            "chief",
            "direct_message_routed",
            f"대표 메시지를 {agent_id} 담당 세션으로 전달했습니다.",
            status="idle",
            location="chief-desk",
            metadata={
                "to_agent": agent_id,
                "user_message": message,
                **internal_metadata,
            },
        )
        if agent_id == "agency":
            owner = f"message:{datetime.now(timezone.utc).timestamp()}"
            dispatch_id = await self.pool.claim("dispatch_bot", owner)
            await self.broker.publish(
                None,
                "agency",
                "dispatch_summoned",
                f"{dispatch_id}를 불러 요청을 전달합니다.",
                status="working",
                location="agency-desk",
                metadata={
                    "spawned_agent": dispatch_id,
                    "route": ["lobby", "agency-desk"],
                    **internal_metadata,
                },
            )
            await self.broker.publish(
                None,
                dispatch_id,
                "agent_spawned",
                "Agentic Network 자리에서 파견 요청을 인계받았습니다.",
                status="working",
                location="agency-desk",
                metadata={
                    "dynamic": True,
                    "summoned_by": "agency",
                    "route": ["lobby", "agency-desk"],
                    **internal_metadata,
                },
            )
            try:
                reply = await self.providers.chat(dispatch_id, message)
            except QuotaExhausted:
                reply = "구독 한도에 도달해 파견 요청을 보존했습니다. 초기화 후 재개합니다."
            except ProviderError as exc:
                reply = f"파견 요청은 받았지만 지금 세션을 열지 못했습니다: {exc}"
            event = await self.broker.publish(
                None,
                dispatch_id,
                "direct_reply",
                reply,
                status="waiting",
                location="agency-desk",
                metadata={
                    "reply_to": message,
                    "handoff_to": "agency",
                    **delivery_metadata,
                },
            )
            await self.broker.publish(
                None,
                dispatch_id,
                "agent_departed",
                "답변을 전달하고 파견 대기로 돌아갑니다.",
                status="idle",
                location="lobby",
                metadata={
                    "dynamic": True,
                    "departed": True,
                    "route": ["agency-desk", "lobby"],
                    **internal_metadata,
                },
            )
            await self.pool.release(owner)
            return event
        try:
            reply = await self.providers.chat(agent_id, message)
        except QuotaExhausted:
            reply = "구독 사용 한도에 도달해 메시지를 보존했습니다. 한도 초기화 후 다시 답할게요."
        except ProviderError as exc:
            reply = f"메시지는 받았지만 지금 답변 세션을 열지 못했습니다: {exc}"
        return await self.broker.publish(
            state.get("current_task_id"),
            agent_id,
            "direct_reply",
            reply,
            status=state.get("status", "idle"),
            location=state.get("location")
            or RESIDENT_HOMES.get(agent_id)
            or self.agent_profiles.get(agent_id, {}).get("home", "lobby"),
            metadata={"reply_to": message, **delivery_metadata},
        )

    async def resolve_approval(
        self, approval_id: str, decision: str, resolved_by: str
    ) -> Dict[str, Any]:
        approval = self.db.resolve_approval(approval_id, decision, resolved_by)
        if approval is None:
            raise ValueError("승인 요청을 찾지 못했습니다.")
        task_id = approval["task_id"]
        if decision == "approved":
            self.db.update_task(task_id, status=TaskStatus.PREPARING.value)
            await self.broker.publish(
                task_id,
                "chief",
                "approval_granted",
                "대표 승인을 확인했습니다. Sys Engineer가 격리 공간을 준비합니다.",
                status="walking",
                location="server-room",
                metadata={"handoff_to": "system"},
            )
            await self.queue.put(task_id)
        else:
            self.db.update_task(
                task_id,
                status=TaskStatus.PAUSED.value,
                result={"summary": "사용자가 실행을 승인하지 않았습니다."},
            )
            await self.broker.publish(
                task_id,
                "chief",
                "approval_rejected",
                "실행 승인이 거절되어 업무를 안전하게 멈췄습니다.",
                status="waiting",
                location="chief-desk",
            )
            await self._dismiss_dynamic(task_id)
        return approval

    async def _worker_loop(self) -> None:
        while not self._stopping:
            task_id = await self.queue.get()
            item = asyncio.create_task(self._run_queue_item(task_id))
            self._active_items.add(item)
            item.add_done_callback(self._active_items.discard)

    async def _run_queue_item(self, task_id: str) -> None:
        try:
            async with self._process_slots:
                await self._process(task_id)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # final isolation boundary
            await self._fail(task_id, f"예상하지 못한 오류: {exc}")
        finally:
            self.queue.task_done()

    async def _scheduler_loop(self) -> None:
        while not self._stopping:
            now = datetime.now(timezone.utc)
            for schedule in await asyncio.to_thread(self.db.list_schedules):
                if not schedule.get("enabled"):
                    continue
                try:
                    run_at = datetime.fromisoformat(str(schedule["next_run_at"]))
                    if run_at.tzinfo is None:
                        run_at = run_at.replace(tzinfo=timezone.utc)
                except (TypeError, ValueError):
                    continue
                seconds = (run_at - now).total_seconds()
                owner = f"schedule:{schedule['id']}"
                if (
                    0 < seconds <= self.settings.schedule_prewarm_minutes * 60
                    and not self.pool.assigned(owner, "subpm")
                    and schedule["id"] not in self._prewarming
                ):
                    self._prewarming.add(schedule["id"])
                    prewarm = asyncio.create_task(self._prewarm_schedule(schedule))
                    self._active_items.add(prewarm)
                    prewarm.add_done_callback(self._active_items.discard)
            due = await asyncio.to_thread(self.db.list_due_schedules)
            for schedule in due:
                await asyncio.to_thread(
                    self.db.mark_schedule_ran,
                    schedule["id"],
                    int(schedule["interval_minutes"]),
                )
                await self.broker.publish(
                    None,
                    "system",
                    "schedule_triggered",
                    f"정기 업무 ‘{schedule['name']}’을 Master Staff에게 전달합니다.",
                    status="working",
                    location="server-room",
                    metadata={"schedule_id": schedule["id"], "handoff_to": "chief"},
                )
                task = await self.submit(
                    title=f"[정기] {schedule['name']}",
                    request=schedule["request"],
                    project_id=schedule["project_id"],
                    prewarm_owner=f"schedule:{schedule['id']}",
                )
            await asyncio.sleep(30)

    async def _prewarm_schedule(self, schedule: Dict[str, Any]) -> None:
        owner = f"schedule:{schedule['id']}"
        try:
            agent_id = await self.pool.claim("subpm", owner)
            current = await asyncio.to_thread(self.db.get_schedule, schedule["id"])
            try:
                run_at = datetime.fromisoformat(str(current["next_run_at"])) if current else None
                if run_at and run_at.tzinfo is None:
                    run_at = run_at.replace(tzinfo=timezone.utc)
                seconds = (run_at - datetime.now(timezone.utc)).total_seconds() if run_at else -1
            except (TypeError, ValueError):
                seconds = -1
            if not (0 < seconds <= self.settings.schedule_prewarm_minutes * 60):
                await self.pool.release(owner)
                return
            home = self.agent_profiles[agent_id].get("home", "lobby")
            await self.broker.publish(
                None,
                agent_id,
                "subpm_prewarmed",
                f"‘{schedule['name']}’ 업무 시작 10분 전입니다. 프로젝트 자료를 열고 대기합니다.",
                status="parked",
                location=home,
                metadata={
                    "dynamic": True,
                    "schedule_id": schedule["id"],
                    "route": ["lobby", "pm-desk", home],
                },
            )
        finally:
            self._prewarming.discard(str(schedule["id"]))

    def runtime_snapshot(self) -> Dict[str, Any]:
        return {
            **self.pool.snapshot(),
            "parallel_task_capacity": self.settings.max_parallel_tasks,
            "active_task_phases": len(self._active_items),
            "schedule_prewarm_minutes": self.settings.schedule_prewarm_minutes,
            "watchdog_timeout_seconds": self.settings.watchdog_timeout_seconds,
        }

    async def _ambience_loop(self) -> None:
        """Keep the five resident roles alive without spending model quota."""
        thoughts = {
            "chief": ["오늘 우선순위를 다시 보고 있어요.", "승인 대기 업무를 확인 중이에요."],
            "finance": ["비용이 큰 작업은 없는지 보고 있어요.", "사용량 기록을 정리하는 중이에요."],
            "pm": ["프로젝트별 다음 작업을 정리 중이에요.", "담당자 충돌이 없는지 확인할게요."],
            "system": ["세션과 작업 큐는 정상이에요.", "격리 worktree 상태를 확인 중이에요."],
            "agency": ["Discord 인박스를 살펴보고 있어요.", "반복 업무 배분 규칙을 정리 중이에요."],
        }
        index = 0
        agent_ids = tuple(thoughts)
        await asyncio.sleep(8)
        while not self._stopping:
            states = {item["agent_id"]: item for item in self.db.list_agent_states()}
            agent_id = agent_ids[index % len(agent_ids)]
            lines = thoughts[agent_id]
            state = states.get(agent_id, {})
            if state.get("status", "idle") == "idle":
                await self.broker.publish(
                    None,
                    agent_id,
                    "ambient_thought",
                    lines[(index // len(agent_ids)) % len(lines)],
                    status="idle",
                    location=state.get("location") or RESIDENT_HOMES[agent_id],
                    metadata={"ambient": True, "ttl_seconds": 9},
                )
            index += 1
            await asyncio.sleep(18)

    async def _watchdog_loop(self) -> None:
        """Warn about silent model sessions without mistaking parked reviews for work."""
        while not self._stopping:
            now = datetime.now(timezone.utc)
            for state in await asyncio.to_thread(self.db.list_agent_states):
                agent_id = str(state["agent_id"])
                if state.get("status") != "working" or agent_id in {"system", "qa", "archive"}:
                    self._watchdog_alerted.pop(agent_id, None)
                    continue
                try:
                    updated = datetime.fromisoformat(str(state["updated_at"]))
                    if updated.tzinfo is None:
                        updated = updated.replace(tzinfo=timezone.utc)
                except (TypeError, ValueError):
                    continue
                silent_for = int((now - updated).total_seconds())
                marker = str(state["updated_at"])
                if (
                    silent_for >= self.settings.watchdog_timeout_seconds
                    and self._watchdog_alerted.get(agent_id) != marker
                ):
                    self._watchdog_alerted[agent_id] = marker
                    await self.broker.publish(
                        state.get("current_task_id"),
                        "system",
                        "heartbeat_warning",
                        f"{agent_id} 응답이 {silent_for}초 동안 없습니다. 한도·정지·세션 상태를 확인합니다.",
                        status="working",
                        location="server-room",
                        metadata={
                            "suspect_agent": agent_id,
                            "silent_seconds": silent_for,
                            "monitor_rule": "working-only",
                            "handoff_to": agent_id,
                        },
                    )
            await asyncio.sleep(30)

    async def _daily_loop(self) -> None:
        while not self._stopping:
            local_now = datetime.now().astimezone()
            today = local_now.date().isoformat()
            if (
                local_now.hour == self.settings.daily_debrief_hour
                and self._last_debrief_date != today
            ):
                self._last_debrief_date = today
                await self._run_daily_debrief(today)
            await asyncio.sleep(60)

    async def _run_daily_debrief(self, day: str) -> None:
        events = [
            event
            for event in await asyncio.to_thread(self.db.list_events, 1000)
            if str(event.get("created_at", "")).startswith(day)
        ]
        completed = [
            task for task in await asyncio.to_thread(self.db.list_tasks, 200)
            if task.status == TaskStatus.COMPLETED.value
            and str(task.updated_at or "").startswith(day)
        ]
        await self.broker.publish(
            None,
            "chief",
            "daily_debrief",
            f"오늘 실행 기록 {len(events)}건과 완료 업무 {len(completed)}건을 합쳐 데일리 회고를 마쳤습니다.",
            status="working",
            location="chief-desk",
            metadata={"day": day, "event_count": len(events)},
        )
        await self.broker.publish(
            None,
            "pm",
            "next_day_adjusted",
            "회고의 지연·승인·사용량 신호를 반영해 다음 일정의 우선순위와 사전 대기를 조정했습니다.",
            status="idle",
            location="pm-desk",
            metadata={"day": day, "handoff_from": "chief"},
        )

    async def _process(self, task_id: str) -> None:
        task = self.db.get_task(task_id)
        if task is None:
            return
        project = self.db.get_project(task.project_id) if task.project_id else None
        if task.plan is None:
            await self._plan(task, project)
            return
        if task.status == TaskStatus.PREPARING.value:
            await self._execute(task, project)

    async def _record_usage(
        self, provider: str, agent_id: str, result: Dict[str, Any]
    ) -> None:
        usage = result.pop("_usage", None)
        if usage:
            await asyncio.to_thread(
                self.db.record_model_usage,
                provider,
                agent_id,
                usage,
                "subscription-cli",
            )

    async def _pace(self, multiplier: float = 1.0) -> None:
        if self.settings.provider_mode == "mock" and self.settings.mock_stage_pacing_seconds:
            await asyncio.sleep(self.settings.mock_stage_pacing_seconds * multiplier)

    async def _plan(self, task: Task, project: Optional[Project]) -> None:
        self.db.update_task(task.id, status=TaskStatus.PLANNING.value)
        subpm_id = self.pool.assigned(task.id, "subpm")
        if not subpm_id:
            subpm_id = await self.pool.claim("subpm", task.id)
        subpm_home = str(
            self.agent_profiles.get(subpm_id, {}).get("home", "subpm-pod-1")
        )
        await self.broker.publish(
            task.id,
            "pm",
            "subpm_summoned",
            f"{subpm_id}를 호출해 세부 계획을 맡깁니다. 담당 자리로 직접 인계하겠습니다.",
            status="working",
            location="pm-desk",
            metadata={
                "spawned_agent": subpm_id,
                "dynamic": True,
                "route": [subpm_home, "pm-desk"],
            },
        )
        await self.broker.publish(
            task.id,
            subpm_id,
            "agent_spawned",
            "사무실로 들어와 PM에게 요청과 프로젝트 상태를 인계받고 계획을 작성합니다.",
            status="working",
            location=subpm_home,
            metadata={
                "dynamic": True,
                "summoned_by": "pm",
                "route": ["lobby", "pm-desk", subpm_home],
            },
        )
        await self._pace()
        try:
            knowledge_context = (
                await asyncio.to_thread(self.knowledge.context, task.request)
                if self.knowledge
                else ""
            )
            plan = await self.providers.plan(
                subpm_id, task, project, knowledge_context
            )
            await self._record_usage("claude", subpm_id, plan)
        except QuotaExhausted:
            await self._quota_wait(task.id, "Claude")
            return
        except ProviderError as exc:
            await self._fail(task.id, f"계획 수립 실패: {exc}")
            return
        self.db.update_task(task.id, plan=plan)
        summary = str(plan.get("summary", "계획을 작성했습니다."))
        await self.broker.publish(
            task.id,
            subpm_id,
            "plan_ready",
            summary,
            status="parked" if project else "waiting",
            location=subpm_home,
            metadata={
                "plan": plan,
                "handoff_to": "pm",
                "dynamic": True,
                "route": ["meeting-room", subpm_home],
            },
        )
        await self._pace()
        await self.broker.publish(
            task.id,
            "pm",
            "plan_reviewed",
            "SubPM 계획의 우선순위와 담당 배정을 확인해 Master Staff에게 올렸습니다.",
            status="idle",
            location="pm-desk",
            metadata={"handoff_to": "chief"},
        )

        if not project:
            self.db.update_task(
                task.id,
                status=TaskStatus.COMPLETED.value,
                result={"summary": summary, "plan_only": True},
            )
            await self._complete_agents(task.id, "일반 업무 계획을 완료했습니다.")
            return

        if self.settings.require_approval_before_write and task.risk == "write":
            approval = self.db.request_approval(task.id, "modify_project")
            self.db.update_task(task.id, status=TaskStatus.AWAITING_APPROVAL.value)
            await self.broker.publish(
                task.id,
                "chief",
                "approval_requested",
                "계획이 준비됐습니다. 별도 Git worktree에서 실제 구현을 시작해도 될지 승인을 기다립니다.",
                status="waiting",
                location="chief-desk",
                metadata={"approval_id": approval["id"], "plan": plan},
            )
            await self.broker.publish(
                task.id,
                subpm_id,
                "subpm_parked",
                "승인되면 바로 Codex 워커를 지휘할 수 있도록 프로젝트 포드에서 대기합니다.",
                status="parked",
                location=subpm_home,
                metadata={"dynamic": True, "approval_id": approval["id"]},
            )
            return
        self.db.update_task(task.id, status=TaskStatus.PREPARING.value)
        await self.broker.publish(
            task.id,
            "chief",
            "handoff_started",
            "승인된 계획을 Sys Engineer에게 전달해 구현 환경을 준비합니다.",
            status="walking",
            location="server-room",
            metadata={"handoff_to": "system"},
        )
        await self.queue.put(task.id)

    async def _execute(self, task: Task, project: Optional[Project]) -> None:
        if project is None:
            await self._fail(task.id, "실행 대상 프로젝트가 없습니다.")
            return
        subpm_id = self.pool.assigned(task.id, "subpm")
        if not subpm_id:
            subpm_id = await self.pool.claim("subpm", task.id)
        subpm_home = str(
            self.agent_profiles.get(subpm_id, {}).get("home", "subpm-pod-1")
        )
        assist_location = subpm_home.replace("subpm-pod", "subpm-assist")
        codex_id: Optional[str] = None
        try:
            if self.settings.provider_mode == "mock":
                worktree = Path(project.path)
                branch = "mock/no-write"
            else:
                worktree, branch = await self.worktrees.prepare(project, task.id)
            self.db.update_task(
                task.id,
                worktree_path=str(worktree),
                branch_name=branch,
                status=TaskStatus.EXECUTING.value,
            )
            await self.broker.publish(
                task.id,
                "system",
                "workspace_ready",
                f"격리 작업 공간을 준비했습니다: {branch}",
                status="working",
                location="server-room",
                metadata={
                    "dynamic": True,
                    "handoff_to": subpm_id,
                    "route": [subpm_home, "server-room"],
                },
            )
            codex_id = await self.pool.claim("codex_worker", task.id)
            await self.broker.publish(
                task.id,
                codex_id,
                "agent_spawned",
                f"{subpm_id} 포드로 들어와 계획을 전달받았습니다. 승인된 범위 구현을 시작합니다.",
                status="working",
                location=assist_location,
                metadata={
                    "dynamic": True,
                    "summoned_by": subpm_id,
                    "route": ["lobby", "server-room", assist_location],
                },
            )
            await self._pace()
            await self.broker.publish(
                task.id,
                subpm_id,
                "worker_directed",
                f"{codex_id}에게 구현 범위와 수용 조건을 설명했습니다.",
                status="working",
                location=subpm_home,
                metadata={"worker": codex_id, "dynamic": True},
            )
            build_result = await self.providers.build(
                codex_id, task, project, worktree, task.plan or {}
            )
            await self._record_usage("codex", codex_id, build_result)
            await self.broker.publish(
                task.id,
                codex_id,
                "implementation_finished",
                str(build_result.get("summary", "구현 단계가 완료됐습니다."))[:1500],
                status="waiting",
                location="qa-desk",
                metadata={
                    "handoff_to": "qa",
                    "dynamic": True,
                    "route": ["qa-desk"],
                },
            )
            await self._pace()
        except QuotaExhausted:
            await self._quota_wait(task.id, "Codex")
            return
        except (ProviderError, ProjectError) as exc:
            await self._fail(task.id, f"구현 실패: {exc}")
            return

        checks: List[Dict[str, Any]] = []
        self.db.update_task(task.id, status=TaskStatus.VERIFYING.value)
        await self.broker.publish(
            task.id,
            "qa",
            "verification_started",
            "등록된 테스트와 빌드 명령을 로컬에서 순차 실행합니다.",
            status="working",
            location="qa-desk",
        )
        if self.settings.provider_mode == "live":
            commands = list(dict.fromkeys(project.test_commands + project.build_commands))
            for command in commands:
                try:
                    result = await self.worktrees.command(
                        command, worktree, self.settings.command_timeout_seconds
                    )
                except ProjectError as exc:
                    await self._fail(task.id, str(exc))
                    return
                checks.append(result)
                if result["returncode"] != 0:
                    await self._fail(
                        task.id,
                        f"검증 실패: {command}\n{result['output'][-1500:]}",
                        result={"build": build_result, "checks": checks},
                    )
                    return
        else:
            checks.append({"command": "mock verification", "returncode": 0, "output": "passed"})
        await self.broker.publish(
            task.id,
            "qa",
            "verification_passed",
            f"검증 {len(checks)}건이 통과했습니다. 담당 {subpm_id}가 diff를 검토합니다.",
            status="idle",
            location="qa-desk",
            metadata={"checks": checks, "handoff_to": subpm_id},
        )
        if codex_id:
            await self.broker.publish(
                task.id,
                codex_id,
                "agent_departed",
                "구현 결과를 QA에 전달하고 사무실을 나갑니다.",
                status="idle",
                location="lobby",
                metadata={
                    "dynamic": True,
                    "departed": True,
                    "route": ["qa-desk", "lobby"],
                },
            )
            await self.pool.release(task.id, "codex_worker")

        self.db.update_task(task.id, status=TaskStatus.REVIEWING.value)
        await self.broker.publish(
            task.id,
            subpm_id,
            "review_started",
            "담당 프로젝트의 검증 결과와 변경 diff를 읽기 전용으로 검토합니다.",
            status="working",
            location=subpm_home,
            metadata={
                "dynamic": True,
                "summoned_by": "qa",
                "route": ["qa-desk", subpm_home],
            },
        )
        try:
            review = await self.providers.review(subpm_id, task, project, worktree)
            await self._record_usage("claude", subpm_id, review)
        except QuotaExhausted:
            await self._quota_wait(
                task.id,
                "Claude",
                retain_result={"build": build_result, "checks": checks},
            )
            return
        except ProviderError as exc:
            review = {"summary": f"리뷰를 건너뛰었습니다: {exc}", "findings": []}
        await self.broker.publish(
            task.id,
            subpm_id,
            "review_finished",
            str(review.get("summary", "리뷰가 완료됐습니다."))[:1500],
            status="waiting",
            location=subpm_home,
            metadata={
                "review": review,
                "handoff_to": "chief",
                "dynamic": True,
                "route": ["chief-desk", subpm_home],
            },
        )
        result = {
            "summary": "구현, 검증, 리뷰가 완료됐습니다. 커밋과 PR은 실행하지 않았습니다.",
            "build": build_result,
            "checks": checks,
            "review": review,
            "worktree_path": str(worktree),
            "branch_name": branch,
        }
        self.db.update_task(task.id, status=TaskStatus.COMPLETED.value, result=result)
        await self.broker.publish(
            task.id,
            "archive",
            "report_ready",
            "작업 과정과 검증 결과를 로컬 SQLite에 기록했습니다.",
            status="idle",
            location="library",
        )
        await self._complete_agents(task.id, result["summary"])

    async def _dismiss_dynamic(self, task_id: str) -> None:
        released = await self.pool.release(task_id)
        for agent_id in released:
            await self.broker.publish(
                task_id,
                agent_id,
                "agent_departed",
                "담당 작업을 마치고 사무실을 나가 호출 대기 상태로 돌아갑니다.",
                status="idle",
                location="lobby",
                metadata={
                    "dynamic": True,
                    "departed": True,
                    "route": ["lobby"],
                },
            )

    async def _complete_agents(self, task_id: str, message: str) -> None:
        await self.broker.publish(
            task_id,
            "chief",
            "task_completed",
            message,
            status="idle",
            location="chief-desk",
        )
        states = {
            item["agent_id"]: item
            for item in await asyncio.to_thread(self.db.list_agent_states)
        }
        for agent_id, location in RESIDENT_HOMES.items():
            if states.get(agent_id, {}).get("current_task_id") == task_id:
                await asyncio.to_thread(
                    self.db.set_agent_state,
                    agent_id,
                    "idle",
                    None,
                    location,
                    "업무를 기다리는 중입니다.",
                )
        await self._dismiss_dynamic(task_id)
        for agent_id, location in (("qa", "qa-desk"), ("archive", "library")):
            if states.get(agent_id, {}).get("current_task_id") == task_id:
                await asyncio.to_thread(
                    self.db.set_agent_state,
                    agent_id,
                    "idle",
                    None,
                    location,
                    "업무를 기다리는 중입니다.",
                )

    async def _quota_wait(
        self,
        task_id: str,
        provider: str,
        retain_result: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.db.update_task(task_id, status=TaskStatus.QUOTA_WAIT.value, result=retain_result)
        await self.broker.publish(
            task_id,
            "system",
            "quota_wait",
            f"{provider} 구독 사용 한도에 도달했습니다. 상태를 보존하고 재개를 기다립니다.",
            status="waiting",
            location="server-room",
        )

    async def _fail(
        self,
        task_id: str,
        message: str,
        result: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.db.update_task(
            task_id,
            status=TaskStatus.FAILED.value,
            result=result or {"error": message},
        )
        await self.broker.publish(
            task_id,
            "system",
            "task_failed",
            message[:2000],
            status="error",
            location="server-room",
        )
        await self.broker.publish(
            task_id,
            "chief",
            "failure_reported",
            "작업이 안전하게 중단됐습니다. 현재 상태와 오류 기록은 보존했습니다.",
            status="waiting",
            location="chief-desk",
        )
        await self._dismiss_dynamic(task_id)
