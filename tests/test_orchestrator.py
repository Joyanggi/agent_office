import asyncio
from pathlib import Path

from agent_office.db import Database
from agent_office.events import EventBroker
from agent_office.models import Project
from agent_office.orchestrator import Orchestrator
from agent_office.providers import ProviderBundle
from agent_office.settings import Settings


def make_settings(tmp_path: Path) -> Settings:
    return Settings(
        root=tmp_path,
        office_name="Test Office",
        database_path=tmp_path / "office.db",
        worktree_root=tmp_path / "worktrees",
        max_concurrent_model_jobs=1,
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
    )


def test_write_task_waits_for_approval_then_completes(tmp_path: Path):
    async def scenario():
        settings = make_settings(tmp_path)
        db = Database(settings.database_path)
        project = db.register_project(
            Project(
                id="p1",
                name="generic",
                path=str(tmp_path),
                default_branch="main",
                test_commands=["echo test"],
            )
        )
        broker = EventBroker(db)
        orchestrator = Orchestrator(
            settings, db, broker, ProviderBundle(settings)
        )
        await orchestrator.start()
        task = await orchestrator.submit(
            "new feature", "implement a generic feature", project.id
        )
        await orchestrator.queue.join()
        waiting = db.get_task(task.id)
        assert waiting is not None
        assert waiting.status == "awaiting_approval"
        approval = db.list_approvals("pending")[0]
        await orchestrator.resolve_approval(approval["id"], "approved", "tester")
        await orchestrator.queue.join()
        completed = db.get_task(task.id)
        assert completed is not None
        assert completed.status == "completed"
        assert completed.branch_name == "mock/no-write"
        agent_ids = {event["agent_id"] for event in db.list_events(100)}
        assert "chief" in agent_ids
        assert "pm" in agent_ids
        assert "subpm-1" in agent_ids
        assert "codex-1" in agent_ids
        assert "qa" in agent_ids
        review_events = [
            event for event in db.list_events(100)
            if event["kind"] == "review_finished"
        ]
        assert review_events[0]["agent_id"] == "subpm-1"
        states = {state["agent_id"]: state for state in db.list_agent_states()}
        assert states["chief"]["location"] == "chief-desk"
        assert states["codex-1"]["status"] == "idle"
        assert states["subpm-1"]["status"] == "idle"
        assert orchestrator.runtime_snapshot()["active_dynamic_agents"] == 0
        await orchestrator.stop()

    asyncio.run(scenario())


def test_direct_message_preserves_discord_delivery_identity(tmp_path: Path):
    async def scenario():
        settings = make_settings(tmp_path)
        db = Database(settings.database_path)
        broker = EventBroker(db)
        orchestrator = Orchestrator(
            settings,
            db,
            broker,
            ProviderBundle(settings),
        )
        result = await orchestrator.direct_message(
            "system",
            "상태 알려줘",
            delivery={
                "discord_agent_id": "system",
                "discord_channel_id": "123",
            },
        )
        assert result["agent_id"] == "system"
        assert result["metadata"]["discord_agent_id"] == "system"
        assert result["metadata"]["discord_channel_id"] == "123"
        routed = [
            event
            for event in db.list_events(10)
            if event["kind"] == "direct_message_routed"
        ][0]
        assert routed["metadata"]["discord_silent"] is True

    asyncio.run(scenario())
