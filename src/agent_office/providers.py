from __future__ import annotations

import asyncio
import json
import shutil
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .agent_runtime import AgentSessionRegistry
from .models import Project, Task
from .settings import Settings


class ProviderError(RuntimeError):
    pass


class QuotaExhausted(ProviderError):
    pass


class SharedModelRuntime:
    """Bound concurrent subscription-backed CLI jobs without merging agents.

    Every agent keeps its own persistent session lock. This semaphore only limits
    how many heavy Claude/Codex calls may run at once on the current host.
    """

    def __init__(self, capacity: int = 3):
        self.capacity = max(1, capacity)
        self._semaphore = asyncio.Semaphore(self.capacity)
        self.waiting_jobs = 0
        self._active: Dict[str, Dict[str, Any]] = {}

    @asynccontextmanager
    async def slot(self, provider: str, role: str, agent_id: str):
        self.waiting_jobs += 1
        try:
            await self._semaphore.acquire()
        except BaseException:
            self.waiting_jobs = max(0, self.waiting_jobs - 1)
            raise
        self.waiting_jobs = max(0, self.waiting_jobs - 1)
        job_id = uuid.uuid4().hex
        self._active[job_id] = {
            "job_id": job_id,
            "provider": provider,
            "role": role,
            "agent_id": agent_id,
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            yield
        finally:
            self._active.pop(job_id, None)
            self._semaphore.release()

    def snapshot(self) -> Dict[str, Any]:
        jobs = list(self._active.values())
        first = jobs[0] if jobs else {}
        return {
            "capacity": self.capacity,
            "active_jobs": len(jobs),
            "waiting_jobs": self.waiting_jobs,
            "active_provider": first.get("provider"),
            "active_role": first.get("role"),
            "started_at": first.get("started_at"),
            "jobs": jobs,
        }


def _extract_json(value: str) -> Dict[str, Any]:
    value = value.strip()
    try:
        parsed = json.loads(value)
        if isinstance(parsed, dict):
            if isinstance(parsed.get("result"), str):
                return _extract_json(parsed["result"])
            return parsed
    except json.JSONDecodeError:
        pass
    start = value.find("{")
    end = value.rfind("}")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(value[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {"summary": value[:4000], "steps": []}


def _usage_from_mapping(value: Dict[str, Any]) -> Dict[str, Any]:
    usage = value.get("usage") if isinstance(value.get("usage"), dict) else {}
    result = value.get("result") if isinstance(value.get("result"), dict) else {}
    if not usage and isinstance(result.get("usage"), dict):
        usage = result["usage"]
    aliases = {
        "input_tokens": ("input_tokens", "input", "prompt_tokens"),
        "output_tokens": ("output_tokens", "output", "completion_tokens"),
        "cache_read_tokens": ("cache_read_input_tokens", "cache_read_tokens"),
        "cache_write_tokens": ("cache_creation_input_tokens", "cache_write_tokens"),
    }
    extracted: Dict[str, Any] = {}
    for target, keys in aliases.items():
        for key in keys:
            if key in usage:
                extracted[target] = int(usage.get(key) or 0)
                break
    cost = value.get("total_cost_usd", result.get("total_cost_usd"))
    if cost is not None:
        extracted["cost_usd"] = float(cost or 0)
    return extracted


def _extract_usage(value: str) -> Dict[str, Any]:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return _usage_from_mapping(parsed) if isinstance(parsed, dict) else {}


def _extract_codex_jsonl(value: str) -> Dict[str, Any]:
    """Extract the final assistant text and usage from Codex JSONL events."""
    last_message = ""
    events: List[Dict[str, Any]] = []
    usage: Dict[str, Any] = {}
    for line in value.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        events.append(event)
        for key, amount in _usage_from_mapping(event).items():
            if key == "cost_usd":
                usage[key] = max(float(usage.get(key, 0)), float(amount))
            else:
                usage[key] = max(int(usage.get(key, 0)), int(amount))
        candidate = event.get("message") or event.get("text")
        item = event.get("item")
        if isinstance(item, dict) and item.get("type") == "agent_message":
            candidate = item.get("text") or candidate
        if isinstance(candidate, str):
            last_message = candidate
    result: Dict[str, Any] = {
        "summary": last_message or value[-4000:],
        "event_count": len(events),
    }
    if usage:
        result["_usage"] = usage
    return result


class CommandProvider:
    def __init__(
        self,
        settings: Settings,
        runtime: SharedModelRuntime,
        provider_name: str,
        role_name: str,
        agent_id: str,
    ):
        self.settings = settings
        self.runtime = runtime
        self.provider_name = provider_name
        self.role_name = role_name
        self.agent_id = agent_id

    async def run(
        self,
        command: List[str],
        prompt: str,
        cwd: Path,
        timeout: Optional[int] = None,
    ) -> str:
        if not self.settings.allow_model_execution:
            raise ProviderError(
                "모델 실행이 잠겨 있습니다. .env에서 "
                "AGENT_OFFICE_ALLOW_MODEL_EXECUTION=true로 명시해야 합니다."
            )
        if shutil.which(command[0]) is None:
            raise ProviderError(f"실행 파일을 찾지 못했습니다: {command[0]}")
        async with self.runtime.slot(
            self.provider_name, self.role_name, self.agent_id
        ):
            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=str(cwd),
                env=self.settings.provider_environment(),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(prompt.encode("utf-8")),
                    timeout=timeout or self.settings.model_timeout_seconds,
                )
            except asyncio.TimeoutError:
                process.terminate()
                await process.wait()
                raise ProviderError("모델 작업 시간이 초과되었습니다.")
        output = stdout.decode(errors="replace")
        error = stderr.decode(errors="replace")
        combined = f"{output}\n{error}".lower()
        if any(
            marker in combined
            for marker in ("rate limit", "usage limit", "quota", "resets at", "한도")
        ):
            raise QuotaExhausted((error or output)[-2000:])
        if process.returncode != 0:
            raise ProviderError((error or output)[-4000:])
        return output


class MockProvider:
    async def plan(
        self,
        task: Task,
        project: Optional[Project],
        knowledge_context: str = "",
    ) -> Dict[str, Any]:
        project_label = project.name if project else "일반 업무"
        return {
            "summary": f"{project_label} 요청을 프로젝트 전담 SubPM이 안전한 단계로 나눴습니다.",
            "steps": [
                {"owner": "chief", "action": "요청 접수와 범위 확인"},
                {"owner": "pm", "action": "우선순위와 담당자 배정"},
                {"owner": "subpm", "action": "저장소 분석과 구현 계획"},
                {"owner": "codex", "action": "승인된 범위 구현"},
                {"owner": "qa", "action": "로컬 검증 명령 실행"},
                {"owner": "reviewer", "action": "diff와 회귀 위험 검토"},
                {"owner": "archive", "action": "결과 기록"},
            ],
            "risks": ["실제 파일 변경 전 사용자 승인이 필요합니다."],
            "acceptance": ["검증 명령이 통과하고 변경사항이 보고됩니다."],
        }

    async def build(
        self, task: Task, project: Project, cwd: Path, plan: Dict[str, Any]
    ) -> Dict[str, Any]:
        return {
            "summary": "모의 실행 모드이므로 저장소는 변경하지 않았습니다.",
            "changed_files": [],
            "notes": ["live 모드에서는 Codex가 별도 worktree에서 작업합니다."],
        }

    async def review(
        self, task: Task, project: Project, cwd: Path
    ) -> Dict[str, Any]:
        return {"summary": "Review Worker의 모의 검토가 완료되었습니다.", "findings": []}

    async def chat(self, agent: Dict[str, Any], message: str) -> str:
        role = str(agent.get("role", "담당 업무"))
        return (
            f"메시지 확인했습니다. 저는 {agent.get('name', agent['id'])}입니다. "
            f"담당 역할은 ‘{role}’입니다. mock 모드라 지금은 기록만 남겼습니다."
        )


class ClaudeRoleProvider(CommandProvider):
    def __init__(
        self,
        settings: Settings,
        runtime: SharedModelRuntime,
        profile: Dict[str, Any],
        sessions: AgentSessionRegistry,
        role_name: str,
    ):
        super().__init__(
            settings, runtime, "claude", role_name, str(profile["id"])
        )
        self.profile = profile
        self.sessions = sessions

    def _base_command(self, session_args: List[str], tools: str) -> List[str]:
        command = [
            "claude",
            "-p",
            "--output-format",
            "json",
            "--permission-mode",
            "plan",
            "--tools",
            tools,
            "--name",
            str(self.profile.get("session_name") or self.agent_id),
            *session_args,
        ]
        model = str(self.profile.get("model") or "default")
        if model != "default":
            command.extend(["--model", model])
        effort = str(self.profile.get("effort") or "low")
        if effort:
            command.extend(["--effort", effort])
        return command

    async def _run_claude(self, prompt: str, cwd: Path, tools: str) -> str:
        try:
            async with self.sessions.claim(self.agent_id) as session_args:
                output = await self.run(
                    self._base_command(session_args, tools), prompt, cwd
                )
        except ProviderError as exc:
            # A moved machine, a deleted Claude history entry, or the legacy
            # background-session bug can leave an initialized flag pointing to
            # a conversation that no longer exists. Recreate the deterministic
            # call session once; other provider failures must remain visible.
            if "No conversation found with session ID" not in str(exc):
                raise
            self.sessions.mark_uninitialized(self.agent_id)
            async with self.sessions.claim(self.agent_id) as session_args:
                output = await self.run(
                    self._base_command(session_args, tools), prompt, cwd
                )
            self.sessions.mark_initialized(self.agent_id)
        else:
            self.sessions.mark_initialized(self.agent_id)
        return output

    async def plan(
        self,
        task: Task,
        project: Optional[Project],
        knowledge_context: str = "",
    ) -> Dict[str, Any]:
        context = (
            f"프로젝트 이름: {project.name}\n경로: {project.path}\n"
            f"기본 브랜치: {project.default_branch}\n"
            f"빌드 명령: {project.build_commands}\n테스트 명령: {project.test_commands}"
            if project
            else "프로젝트에 종속되지 않은 일반 업무"
        )
        prompt = f"""
{self.profile.get('system_prompt', '')}
파일을 수정하거나 명령을 실행하지 말고 요청을 분석하세요.

{context}

요청: {task.request}

연결된 Notion/Obsidian에서 찾은 참고 문맥:
{knowledge_context or "관련 문맥 없음"}

반드시 다음 키를 가진 JSON 객체만 반환하세요.
summary: 한국어 한 문단
steps: owner와 action을 가진 배열
risks: 문자열 배열
acceptance: 문자열 배열
""".strip()
        cwd = Path(project.path) if project else self.settings.root
        raw = await self._run_claude(prompt, cwd, "Read,Glob,Grep")
        parsed = _extract_json(raw)
        usage = _extract_usage(raw)
        if usage:
            parsed["_usage"] = usage
        return parsed

    async def review(
        self, task: Task, project: Project, cwd: Path
    ) -> Dict[str, Any]:
        prompt = f"""
{self.profile.get('system_prompt', '')}
현재 Git worktree의 변경사항을 읽기 전용으로 검토하세요.
작업 요청: {task.request}
치명적 문제, 회귀 위험, 테스트 누락만 지적하세요.
JSON 객체로 summary와 findings 배열을 반환하세요.
""".strip()
        raw = await self._run_claude(
            prompt,
            cwd,
            "Read,Glob,Grep,Bash(git diff:*),Bash(git status:*)",
        )
        parsed = _extract_json(raw)
        usage = _extract_usage(raw)
        if usage:
            parsed["_usage"] = usage
        return parsed

    async def chat(self, message: str, cwd: Path) -> str:
        prompt = f"""
{self.profile.get('system_prompt', '')}
사용자가 사무실 대화창에서 직접 보낸 메시지입니다.
권한이 필요한 실제 작업은 수행하지 말고, 담당 역할의 관점에서 짧게 답하세요.

메시지: {message}
""".strip()
        output = await self._run_claude(prompt, cwd, "Read,Glob,Grep")
        parsed = _extract_json(output)
        return str(parsed.get("summary") or parsed.get("result") or output)[:2000]


class CodexProvider(CommandProvider):
    def __init__(
        self,
        settings: Settings,
        runtime: SharedModelRuntime,
        profile: Dict[str, Any],
        agent_id: Optional[str] = None,
    ):
        super().__init__(
            settings,
            runtime,
            "codex",
            "implementation",
            agent_id or str(profile.get("id") or "codex-1"),
        )
        self.profile = profile

    def _command(self, cwd: Path, sandbox: str) -> List[str]:
        command = [
            "codex",
            "exec",
            "--json",
            "--cd",
            str(cwd),
            "--sandbox",
            sandbox,
        ]
        model = str(self.profile.get("model") or "default")
        if model != "default":
            command.extend(["--model", model])
        command.append("-")
        return command

    async def build(
        self,
        task: Task,
        project: Project,
        cwd: Path,
        plan: Dict[str, Any],
    ) -> Dict[str, Any]:
        prompt = f"""
You are the implementation worker in a local Agent Office.
Work only inside the current Git worktree. Never commit, push, open a PR,
change credentials, access production, or bypass sandbox/approval controls.

Project: {project.name}
User request: {task.request}
Approved plan: {json.dumps(plan, ensure_ascii=False)}

Inspect the repository, implement only the approved scope, and run focused checks.
End with a concise Korean summary including changed files and checks run.
""".strip()
        output = await self.run(
            self._command(cwd, "workspace-write"), prompt, cwd
        )
        return _extract_codex_jsonl(output)

    async def chat(self, message: str, cwd: Path) -> str:
        prompt = (
            "You are the read-only Codex Worker in Agent Office. Reply briefly in Korean "
            "to this direct message without modifying files:\n\n" + message
        )
        output = await self.run(self._command(cwd, "read-only"), prompt, cwd)
        return str(_extract_codex_jsonl(output)["summary"])[-2000:]


class ProviderBundle:
    def __init__(
        self,
        settings: Settings,
        agents: Optional[List[Dict[str, Any]]] = None,
        sessions: Optional[AgentSessionRegistry] = None,
    ):
        agents = agents or [
            {
                "id": "subpm-1", "name": "SubPM 1", "provider": "claude",
                "kind": "subpm", "residency": "on_demand",
            },
            {
                "id": "codex-1", "name": "Codex Worker 1", "provider": "codex",
                "kind": "codex_worker", "residency": "on_demand",
            },
            {
                "id": "dispatch-1", "name": "Dispatch Bot", "provider": "claude",
                "kind": "dispatch_bot", "residency": "on_demand",
            },
        ]
        self.settings = settings
        self.agents = {str(agent["id"]): agent for agent in agents}
        self.runtime = SharedModelRuntime(settings.max_concurrent_model_jobs)
        self.sessions = sessions or AgentSessionRegistry(settings, agents)
        self.mock = MockProvider()
        if settings.provider_mode == "live":
            self.planner = self._claude("subpm-1", "planning")
            self.builder = CodexProvider(
                settings, self.runtime, self._profile("codex-1", "codex")
            )
            self.reviewer = self._claude("subpm-1", "review")
        else:
            self.planner = self.mock
            self.builder = self.mock
            self.reviewer = self.mock

    def _profile(self, agent_id: str, provider: str = "claude") -> Dict[str, Any]:
        return self.agents.get(agent_id, {"id": agent_id, "provider": provider})

    def _claude(self, agent_id: str, role: str) -> ClaudeRoleProvider:
        return ClaudeRoleProvider(
            self.settings,
            self.runtime,
            self._profile(agent_id),
            self.sessions,
            role,
        )

    async def plan(
        self,
        agent_id: str,
        task: Task,
        project: Optional[Project],
        knowledge_context: str = "",
    ) -> Dict[str, Any]:
        if self.settings.provider_mode != "live":
            return await self.mock.plan(task, project, knowledge_context)
        return await self._claude(agent_id, "planning").plan(
            task, project, knowledge_context
        )

    async def build(
        self,
        agent_id: str,
        task: Task,
        project: Project,
        cwd: Path,
        plan: Dict[str, Any],
    ) -> Dict[str, Any]:
        if self.settings.provider_mode != "live":
            return await self.mock.build(task, project, cwd, plan)
        profile = self._profile(agent_id, "codex")
        return await CodexProvider(
            self.settings, self.runtime, profile, agent_id
        ).build(task, project, cwd, plan)

    async def review(
        self,
        agent_id: str,
        task: Task,
        project: Project,
        cwd: Path,
    ) -> Dict[str, Any]:
        if self.settings.provider_mode != "live":
            return await self.mock.review(task, project, cwd)
        return await self._claude(agent_id, "review").review(task, project, cwd)

    async def chat(self, agent_id: str, message: str, cwd: Optional[Path] = None) -> str:
        profile = self.agents.get(agent_id)
        if profile is None:
            raise ProviderError("에이전트 프로필을 찾지 못했습니다.")
        if self.settings.provider_mode != "live":
            return await self.mock.chat(profile, message)
        resolved_cwd = cwd or self.settings.root
        if profile.get("provider") == "codex":
            return await CodexProvider(
                self.settings, self.runtime, profile
            ).chat(message, resolved_cwd)
        return await self._claude(agent_id, "direct-message").chat(
            message, resolved_cwd
        )

    def runtime_snapshot(self) -> Dict[str, Any]:
        snapshot = self.runtime.snapshot()
        snapshot["assignments"] = {
            "command": "chief",
            "portfolio": "pm",
            "project_planning": "subpm pool (4)",
            "implementation": "codex worker pool (2)",
            "verification": "local-qa",
            "review": "assigned subpm",
            "operations": "system",
            "dispatch": "agency + dispatch bot pool (1)",
            "budget": "finance",
            "archive": "local-sqlite",
        }
        return snapshot
