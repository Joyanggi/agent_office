from __future__ import annotations

import asyncio
import json
import os
import signal
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional

from .settings import Settings


SESSION_NAMESPACE = uuid.UUID("c3a08cf4-aabd-4f6a-b7bf-e9f538761a5e")


class AgentSessionRegistry:
    """Own persistent call sessions and optional resident background processes.

    The deterministic session ID belongs to non-interactive model calls. Claude
    Code assigns a separate session ID to ``--bg`` agents, so background presence
    must never mark the call conversation as initialized. Keeping those IDs
    separate lets the office retain one live process per resident while API and
    Discord messages safely use resumable ``claude -p`` conversations.
    """

    def __init__(self, settings: Settings, agents: List[Dict[str, Any]]):
        self.settings = settings
        self.agents = {agent["id"]: agent for agent in agents}
        self.state_path = (
            settings.session_state_path
            or settings.root / "data" / "agent-sessions.json"
        )
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self._locks = {agent_id: asyncio.Lock() for agent_id in self.agents}
        self._processes: Dict[str, asyncio.subprocess.Process] = {}
        self._background_agents: Dict[str, Dict[str, Any]] = {}
        self._poller: Optional[asyncio.Task] = None
        self._errors: Dict[str, str] = {}
        self._state = self._load_state()

    def _load_state(self) -> Dict[str, Dict[str, Any]]:
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {}

    def _save_state(self) -> None:
        temporary = self.state_path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(self._state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.state_path)

    def session_id(self, agent_id: str) -> str:
        existing = self._state.get(agent_id, {}).get("session_id")
        if existing:
            return str(existing)
        value = str(
            uuid.uuid5(
                SESSION_NAMESPACE,
                f"{self.settings.office_name}:{agent_id}",
            )
        )
        self._state.setdefault(agent_id, {})["session_id"] = value
        self._state[agent_id].setdefault("initialized", False)
        self._save_state()
        return value

    def is_initialized(self, agent_id: str) -> bool:
        return bool(self._state.get(agent_id, {}).get("initialized", False))

    def mark_initialized(self, agent_id: str) -> None:
        self._state.setdefault(agent_id, {})["session_id"] = self.session_id(agent_id)
        self._state[agent_id]["initialized"] = True
        self._save_state()

    def mark_uninitialized(self, agent_id: str) -> None:
        self._state.setdefault(agent_id, {})["session_id"] = self.session_id(agent_id)
        self._state[agent_id]["initialized"] = False
        self._save_state()

    @asynccontextmanager
    async def claim(self, agent_id: str) -> AsyncIterator[List[str]]:
        lock = self._locks.setdefault(agent_id, asyncio.Lock())
        async with lock:
            session_id = self.session_id(agent_id)
            if self.is_initialized(agent_id):
                yield ["--resume", session_id]
            else:
                yield ["--session-id", session_id]

    async def start(self) -> None:
        if (
            self.settings.provider_mode != "live"
            or not self.settings.allow_model_execution
            or not self.settings.resident_processes_enabled
        ):
            return
        # Claude background agents survive the short launcher process and may
        # still be alive after a web-server restart. Reuse exact office names
        # instead of spawning duplicates.
        await self._refresh_background_agents()
        for agent in self.agents.values():
            if agent.get("residency") != "resident":
                continue
            if agent.get("provider") != "claude":
                continue
            if str(agent["id"]) in self._background_agents:
                continue
            await self._start_resident(agent)
        await asyncio.sleep(0.4)
        await self._refresh_background_agents()
        self._poller = asyncio.create_task(self._poll_background_agents())

    async def _start_resident(self, agent: Dict[str, Any]) -> None:
        agent_id = str(agent["id"])
        if shutil.which("claude") is None:
            self._errors[agent_id] = "claude 실행 파일을 찾지 못했습니다."
            return
        command = [
            "claude",
            "--bg",
            "--name",
            str(agent.get("session_name") or agent.get("name") or agent_id),
            "--permission-mode",
            "plan",
        ]
        model = str(agent.get("model") or "default")
        if model != "default":
            command.extend(["--model", model])
        effort = str(agent.get("effort") or "low")
        if effort:
            command.extend(["--effort", effort])
        system_prompt = str(agent.get("system_prompt") or agent.get("role") or "")
        if system_prompt:
            command.extend(["--system-prompt", system_prompt])
        try:
            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=str(self.settings.root),
                env=self.settings.provider_environment(),
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            self._processes[agent_id] = process
        except OSError as exc:
            self._errors[agent_id] = str(exc)

    async def _poll_background_agents(self) -> None:
        while True:
            await asyncio.sleep(15)
            await self._refresh_background_agents()

    async def _refresh_background_agents(self) -> None:
        if shutil.which("claude") is None:
            return
        try:
            process = await asyncio.create_subprocess_exec(
                "claude",
                "agents",
                "--json",
                "--cwd",
                str(self.settings.root),
                cwd=str(self.settings.root),
                env=self.settings.provider_environment(),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(process.communicate(), timeout=10)
            payload = json.loads(stdout.decode(errors="replace") or "[]")
            rows = payload if isinstance(payload, list) else []
        except (OSError, asyncio.TimeoutError, json.JSONDecodeError):
            return
        active: Dict[str, Dict[str, Any]] = {}
        for agent_id, profile in self.agents.items():
            session_id = self.session_id(agent_id)
            session_name = str(profile.get("session_name") or profile.get("name") or agent_id)
            match = next(
                (
                    row
                    for row in rows
                    if isinstance(row, dict)
                    and (
                        str(row.get("session_id") or row.get("sessionId") or row.get("id")) == session_id
                        or str(row.get("name") or row.get("session_name")) == session_name
                    )
                ),
                None,
            )
            if match:
                active[agent_id] = match
        self._background_agents = active

    async def restart_resident(self, agent_id: str) -> bool:
        """Restart one Claude background presence after a profile change.

        Provider calls use a separate resumable conversation, so this only
        replaces the idle resident process. On-demand and Codex agents need no
        restart because their next command is built from the updated profile.
        """
        profile = self.agents.get(agent_id)
        if not profile:
            return False
        if (
            profile.get("provider") != "claude"
            or profile.get("residency") != "resident"
            or self.settings.provider_mode != "live"
            or not self.settings.allow_model_execution
            or not self.settings.resident_processes_enabled
        ):
            return False

        await self._refresh_background_agents()
        existing = self._background_agents.get(agent_id)
        if existing:
            try:
                pid = int(existing.get("pid") or 0)
            except (TypeError, ValueError):
                pid = 0
            if pid > 0:
                try:
                    os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                except OSError as exc:
                    self._errors[agent_id] = str(exc)
                    return False
            for _ in range(20):
                await asyncio.sleep(0.2)
                await self._refresh_background_agents()
                if agent_id not in self._background_agents:
                    break

        await self._start_resident(profile)
        for _ in range(25):
            await asyncio.sleep(0.2)
            await self._refresh_background_agents()
            if agent_id in self._background_agents:
                self._errors.pop(agent_id, None)
                return True
        self._errors[agent_id] = "모델 변경 후 상주 세션을 다시 시작하지 못했습니다."
        return False

    async def stop(self) -> None:
        if self._poller:
            self._poller.cancel()
            try:
                await self._poller
            except asyncio.CancelledError:
                pass
            self._poller = None
        processes = list(self._processes.values())
        for process in processes:
            if process.returncode is None:
                process.terminate()
        if processes:
            await asyncio.gather(
                *(process.wait() for process in processes),
                return_exceptions=True,
            )
        self._processes.clear()

    def snapshot(self) -> Dict[str, Any]:
        agents = []
        running_residents = 0
        active_dynamic = 0
        for agent in self.agents.values():
            agent_id = str(agent["id"])
            process = self._processes.get(agent_id)
            running = bool(
                agent_id in self._background_agents
                or (process and process.returncode is None)
            )
            if running and agent.get("residency") == "resident":
                running_residents += 1
            if running and agent.get("residency") != "resident":
                active_dynamic += 1
            agents.append(
                {
                    "id": agent_id,
                    "name": agent.get("name", agent_id),
                    "provider": agent.get("provider", "local"),
                    "model": agent.get("model", "default"),
                    "effort": agent.get("effort", "low"),
                    "residency": agent.get("residency", "on_demand"),
                    "session_id": self.session_id(agent_id),
                    "initialized": self.is_initialized(agent_id),
                    "running": running,
                    "pid": process.pid if process and process.returncode is None else None,
                    "background": self._background_agents.get(agent_id),
                    "error": self._errors.get(agent_id),
                }
            )
        configured_residents = sum(
            1 for agent in self.agents.values() if agent.get("residency") == "resident"
        )
        return {
            "configured_residents": configured_residents,
            "running_residents": running_residents,
            "max_dynamic_agents": self.settings.max_dynamic_agents,
            "active_dynamic_agents": active_dynamic,
            "resident_processes_enabled": self.settings.resident_processes_enabled,
            "agents": agents,
        }
