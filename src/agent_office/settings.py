from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Mapping, Optional


ROOT = Path(__file__).resolve().parents[2]


def _load_env_file(path: Path) -> None:
    """Load a deliberately small .env subset without adding a dependency."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _as_bool(value: str, default: bool = False) -> bool:
    if value == "":
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def _resolve_path(value: str, base: Path = ROOT) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def discord_agent_tokens(environ: Mapping[str, str]) -> Dict[str, str]:
    """Map per-agent environment variables to roster IDs.

    The legacy DISCORD_BOT_TOKEN remains the Master Staff token. Dedicated
    identities use DISCORD_BOT_TOKEN_<AGENT_ID>, with hyphens represented as
    underscores (for example DISCORD_BOT_TOKEN_SUBPM_1).
    """
    tokens: Dict[str, str] = {}
    legacy = environ.get("DISCORD_BOT_TOKEN", "").strip()
    if legacy:
        tokens["chief"] = legacy
    prefix = "DISCORD_BOT_TOKEN_"
    for key, value in environ.items():
        if not key.startswith(prefix) or not value.strip():
            continue
        agent_id = key[len(prefix) :].lower().replace("_", "-")
        if agent_id:
            tokens[agent_id] = value.strip()
    return tokens


@dataclass(frozen=True)
class Settings:
    root: Path
    office_name: str
    database_path: Path
    worktree_root: Path
    max_concurrent_model_jobs: int
    require_approval_before_write: bool
    keep_worktrees_after_completion: bool
    planner_provider: str
    builder_provider: str
    reviewer_provider: str
    model_timeout_seconds: int
    command_timeout_seconds: int
    provider_mode: str
    allow_model_execution: bool
    allow_api_billing: bool
    host: str
    port: int
    discord_bot_token: str
    discord_guild_id: str
    discord_channel_id: str
    discord_webhook_url: str
    discord_owner_user_id: str
    discord_agent_tokens: Dict[str, str] = field(default_factory=dict)
    discord_relay_unconfigured_agents: bool = False
    resident_processes_enabled: bool = False
    max_dynamic_agents: int = 3
    max_parallel_tasks: int = 1
    schedule_prewarm_minutes: int = 10
    watchdog_timeout_seconds: int = 420
    daily_debrief_hour: int = 23
    mock_stage_pacing_seconds: float = 0.0
    session_state_path: Optional[Path] = None
    notion_api_token: str = ""
    notion_workspace_id: str = ""
    notion_tasks_database_id: str = ""
    obsidian_vault_path: Optional[Path] = None
    knowledge_result_limit: int = 6

    @classmethod
    def load(cls, root: Path = ROOT) -> "Settings":
        _load_env_file(root / ".env")
        config_path = Path(
            os.getenv("AGENT_OFFICE_CONFIG", str(root / "config" / "office.json"))
        ).expanduser()
        raw: Dict[str, Any] = json.loads(config_path.read_text(encoding="utf-8"))
        return cls(
            root=root,
            office_name=str(raw.get("office_name", "Agent Office")),
            database_path=_resolve_path(str(raw.get("database_path", "data/office.db")), root),
            worktree_root=_resolve_path(str(raw.get("worktree_root", "worktrees")), root),
            max_concurrent_model_jobs=max(
                1, int(raw.get("max_concurrent_model_jobs", 1))
            ),
            require_approval_before_write=bool(
                raw.get("require_approval_before_write", True)
            ),
            keep_worktrees_after_completion=bool(
                raw.get("keep_worktrees_after_completion", True)
            ),
            planner_provider=str(raw.get("planner_provider", "claude")),
            builder_provider=str(raw.get("builder_provider", "codex")),
            reviewer_provider=str(raw.get("reviewer_provider", "claude")),
            model_timeout_seconds=int(raw.get("model_timeout_seconds", 900)),
            command_timeout_seconds=int(raw.get("command_timeout_seconds", 600)),
            provider_mode=os.getenv("AGENT_OFFICE_PROVIDER_MODE", "mock").lower(),
            allow_model_execution=_as_bool(
                os.getenv("AGENT_OFFICE_ALLOW_MODEL_EXECUTION", "false")
            ),
            allow_api_billing=_as_bool(
                os.getenv("AGENT_OFFICE_ALLOW_API_BILLING", "false")
            ),
            host=os.getenv(
                "AGENT_OFFICE_HOST", str(raw.get("host", "127.0.0.1"))
            ),
            port=int(os.getenv("AGENT_OFFICE_PORT", str(raw.get("port", 8765)))),
            discord_bot_token=os.getenv("DISCORD_BOT_TOKEN", ""),
            discord_guild_id=os.getenv("DISCORD_GUILD_ID", ""),
            discord_channel_id=os.getenv("DISCORD_CHANNEL_ID", ""),
            discord_webhook_url=os.getenv("DISCORD_WEBHOOK_URL", ""),
            discord_owner_user_id=os.getenv("DISCORD_OWNER_USER_ID", ""),
            discord_agent_tokens=discord_agent_tokens(os.environ),
            discord_relay_unconfigured_agents=_as_bool(
                os.getenv("DISCORD_RELAY_UNCONFIGURED_AGENTS", "false")
            ),
            resident_processes_enabled=_as_bool(
                os.getenv(
                    "AGENT_OFFICE_RESIDENT_PROCESSES",
                    str(raw.get("resident_processes_enabled", False)),
                )
            ),
            max_dynamic_agents=max(1, int(raw.get("max_dynamic_agents", 3))),
            max_parallel_tasks=max(1, int(raw.get("max_parallel_tasks", 1))),
            schedule_prewarm_minutes=max(
                0, int(raw.get("schedule_prewarm_minutes", 10))
            ),
            watchdog_timeout_seconds=max(
                60, int(raw.get("watchdog_timeout_seconds", 420))
            ),
            daily_debrief_hour=min(
                23, max(0, int(raw.get("daily_debrief_hour", 23)))
            ),
            mock_stage_pacing_seconds=max(
                0.0, float(raw.get("mock_stage_pacing_seconds", 0.0))
            ),
            session_state_path=(
                _resolve_path(str(raw["session_state_path"]), root)
                if raw.get("session_state_path")
                else None
            ),
            notion_api_token=os.getenv("NOTION_API_TOKEN", ""),
            notion_workspace_id=os.getenv("NOTION_WORKSPACE_ID", ""),
            notion_tasks_database_id=os.getenv("NOTION_TASKS_DATABASE_ID", ""),
            obsidian_vault_path=(
                _resolve_path(os.getenv("OBSIDIAN_VAULT_PATH", ""), root)
                if os.getenv("OBSIDIAN_VAULT_PATH", "")
                else None
            ),
            knowledge_result_limit=max(
                1, int(os.getenv("KNOWLEDGE_RESULT_LIMIT", "6"))
            ),
        )

    def provider_environment(self) -> Dict[str, str]:
        env = dict(os.environ)
        if not self.allow_api_billing:
            for key in (
                "ANTHROPIC_API_KEY",
                "OPENAI_API_KEY",
                "CLAUDE_CODE_USE_BEDROCK",
                "CLAUDE_CODE_USE_VERTEX",
                "CLAUDE_CODE_USE_FOUNDRY",
            ):
                env.pop(key, None)
        return env
