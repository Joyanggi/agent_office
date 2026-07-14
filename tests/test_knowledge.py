from pathlib import Path

from agent_office.knowledge import KnowledgeHub, ObsidianVault
from agent_office.settings import Settings


def test_obsidian_search_reads_markdown_only(tmp_path: Path):
    (tmp_path / "Projects").mkdir()
    (tmp_path / "Projects" / "Alpha.md").write_text(
        "# Alpha\n\n에이전트 일정과 승인 규칙", encoding="utf-8"
    )
    (tmp_path / "ignore.txt").write_text("에이전트", encoding="utf-8")
    vault = ObsidianVault(tmp_path)

    results = vault.search("승인")

    assert vault.status()["state"] == "connected"
    assert vault.status()["note_count"] == 1
    assert results[0]["title"] == "Alpha"
    assert results[0]["path"] == "Projects/Alpha.md"


def test_knowledge_status_waits_for_notion_token(tmp_path: Path):
    settings = Settings(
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
        obsidian_vault_path=tmp_path,
        notion_tasks_database_id="abc",
    )

    status = KnowledgeHub(settings).status()

    assert status["obsidian"]["state"] == "connected"
    assert status["notion"]["state"] == "waiting_for_token"
