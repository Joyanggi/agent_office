from __future__ import annotations

import asyncio
from typing import Any, Dict, Optional, Set

from .db import Database


DEFAULT_LOCATIONS = {
    "chief": "chief-desk",
    "finance": "finance-desk",
    "pm": "pm-desk",
    "system": "server-room",
    "agency": "agency-desk",
    "subpm": "subpm-desk",
    "codex": "codex-desk",
    "reviewer": "review-desk",
    "qa": "qa-desk",
    "archive": "library",
}


class EventBroker:
    def __init__(self, db: Database):
        self.db = db
        self._subscribers: Set[asyncio.Queue] = set()

    async def publish(
        self,
        task_id: Optional[str],
        agent_id: str,
        kind: str,
        message: str,
        *,
        status: str = "working",
        location: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        resolved_location = location or DEFAULT_LOCATIONS.get(agent_id, "lobby")
        event_metadata = dict(metadata or {})
        event_metadata.setdefault("status", status)
        event_metadata.setdefault("location", resolved_location)
        event = await asyncio.to_thread(
            self.db.add_event,
            task_id,
            agent_id,
            kind,
            message,
            event_metadata,
        )
        await asyncio.to_thread(
            self.db.set_agent_state,
            agent_id,
            status,
            task_id,
            resolved_location,
            message,
        )
        stale = []
        for queue in self._subscribers:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                stale.append(queue)
        for queue in stale:
            self._subscribers.discard(queue)
        return event

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._subscribers.discard(queue)


async def seed_idle_agents(db: Database, agents: list) -> None:
    for agent in agents:
        await asyncio.to_thread(
            db.set_agent_state,
            agent["id"],
            "idle",
            None,
            agent.get("home", "lobby"),
            "업무를 기다리는 중입니다.",
        )
