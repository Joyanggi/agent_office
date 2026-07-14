from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class TaskStatus(str, Enum):
    QUEUED = "queued"
    PLANNING = "planning"
    AWAITING_APPROVAL = "awaiting_approval"
    PREPARING = "preparing"
    EXECUTING = "executing"
    VERIFYING = "verifying"
    REVIEWING = "reviewing"
    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED = "paused"
    QUOTA_WAIT = "quota_wait"


class AgentStatus(str, Enum):
    IDLE = "idle"
    WALKING = "walking"
    WORKING = "working"
    WAITING = "waiting"
    ERROR = "error"


@dataclass
class Project:
    id: str
    name: str
    path: str
    default_branch: str
    build_commands: List[str] = field(default_factory=list)
    test_commands: List[str] = field(default_factory=list)
    allowed_paths: List[str] = field(default_factory=lambda: ["."])
    read_only: bool = False
    created_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

@dataclass
class Task:
    id: str
    title: str
    request: str
    status: str
    project_id: Optional[str] = None
    risk: str = "write"
    plan: Optional[Dict[str, Any]] = None
    result: Optional[Dict[str, Any]] = None
    worktree_path: Optional[str] = None
    branch_name: Optional[str] = None
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
