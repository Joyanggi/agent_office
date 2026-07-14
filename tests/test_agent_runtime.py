import asyncio
import json
from pathlib import Path

from agent_office.agent_runtime import AgentSessionRegistry
from agent_office.settings import Settings


def make_settings(tmp_path: Path) -> Settings:
    return Settings(
        root=tmp_path,
        office_name="Portable Office",
        database_path=tmp_path / "office.db",
        worktree_root=tmp_path / "worktrees",
        max_concurrent_model_jobs=3,
        require_approval_before_write=True,
        keep_worktrees_after_completion=True,
        planner_provider="claude",
        builder_provider="codex",
        reviewer_provider="claude",
        model_timeout_seconds=30,
        command_timeout_seconds=30,
        provider_mode="mock",
        allow_model_execution=False,
        allow_api_billing=False,
        host="127.0.0.1",
        port=8765,
        discord_bot_token="",
        discord_guild_id="",
        discord_channel_id="",
        discord_webhook_url="",
        discord_owner_user_id="",
        resident_processes_enabled=True,
        max_dynamic_agents=3,
        session_state_path=tmp_path / "sessions.json",
    )


def test_sessions_are_stable_and_residents_do_not_start_in_mock_mode(tmp_path: Path):
    async def scenario():
        agents = [
            {"id": "chief", "name": "Master Staff", "provider": "claude", "residency": "resident"},
            {"id": "codex", "name": "Codex Worker", "provider": "codex", "residency": "on_demand"},
        ]
        settings = make_settings(tmp_path)
        registry = AgentSessionRegistry(settings, agents)
        first = registry.session_id("chief")
        await registry.start()
        assert await registry.restart_resident("codex") is False
        assert registry.snapshot()["running_residents"] == 0
        assert registry.snapshot()["configured_residents"] == 1
        second = AgentSessionRegistry(settings, agents).session_id("chief")
        assert first == second
        registry.mark_initialized("chief")
        assert registry.is_initialized("chief") is True
        registry.mark_uninitialized("chief")
        assert registry.is_initialized("chief") is False
        raw = json.loads((tmp_path / "sessions.json").read_text(encoding="utf-8"))
        assert raw["chief"]["session_id"] == first
        assert raw["chief"]["initialized"] is False

    asyncio.run(scenario())
