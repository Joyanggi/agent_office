from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional


class DynamicAgentPool:
    """Allocate real on-demand session identities to tasks and schedules.

    Role types are templates; visible actors are concrete session instances.  A
    SubPM may stay parked while approval is pending, while short-lived Codex and
    dispatch workers return to the lobby as soon as their part is complete.
    """

    def __init__(self, agents: List[Dict[str, Any]], capacity: int):
        self.capacity = max(1, capacity)
        self._profiles = {
            str(agent["id"]): agent
            for agent in agents
            if agent.get("residency") != "resident"
        }
        self._by_kind: Dict[str, List[str]] = {}
        for agent_id, profile in self._profiles.items():
            kind = str(profile.get("kind") or agent_id)
            self._by_kind.setdefault(kind, []).append(agent_id)
        self._owners: Dict[str, Dict[str, str]] = {}
        self._agent_owner: Dict[str, str] = {}
        self._condition = asyncio.Condition()

    async def claim(self, kind: str, owner: str) -> str:
        async with self._condition:
            existing = self._owners.get(owner, {}).get(kind)
            if existing:
                return existing
            if kind not in self._by_kind:
                raise RuntimeError(f"등록된 동적 에이전트 종류가 없습니다: {kind}")
            while True:
                total = len(self._agent_owner)
                free = next(
                    (
                        agent_id
                        for agent_id in self._by_kind[kind]
                        if agent_id not in self._agent_owner
                    ),
                    None,
                )
                if free and total < self.capacity:
                    self._agent_owner[free] = owner
                    self._owners.setdefault(owner, {})[kind] = free
                    return free
                await self._condition.wait()

    def assigned(self, owner: str, kind: str) -> Optional[str]:
        return self._owners.get(owner, {}).get(kind)

    async def transfer(self, source_owner: str, target_owner: str) -> None:
        async with self._condition:
            source = self._owners.pop(source_owner, {})
            target = self._owners.setdefault(target_owner, {})
            for kind, agent_id in source.items():
                target[kind] = agent_id
                self._agent_owner[agent_id] = target_owner
            self._condition.notify_all()

    async def release(self, owner: str, kind: Optional[str] = None) -> List[str]:
        async with self._condition:
            assigned = self._owners.get(owner, {})
            kinds = [kind] if kind and kind in assigned else list(assigned)
            released: List[str] = []
            for assigned_kind in kinds:
                agent_id = assigned.pop(assigned_kind, None)
                if agent_id:
                    self._agent_owner.pop(agent_id, None)
                    released.append(agent_id)
            if not assigned:
                self._owners.pop(owner, None)
            self._condition.notify_all()
            return released

    def snapshot(self) -> Dict[str, Any]:
        allocations = [
            {"agent_id": agent_id, "owner": owner, "kind": kind}
            for owner, kinds in self._owners.items()
            for kind, agent_id in kinds.items()
        ]
        return {
            "dynamic_capacity": self.capacity,
            "active_dynamic_agents": len(self._agent_owner),
            "dynamic_allocations": allocations,
        }
