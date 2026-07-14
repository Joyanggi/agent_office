from pathlib import Path

from agent_office.db import Database
from agent_office.models import Project


def test_database_project_task_event_and_approval(tmp_path: Path):
    db = Database(tmp_path / "office.db")
    project = db.register_project(
        Project(
            id="p1",
            name="sample",
            path=str(tmp_path / "sample"),
            default_branch="main",
            build_commands=["echo build"],
            test_commands=["echo test"],
        )
    )
    assert project.name == "sample"
    task = db.create_task("hello", "do the work", project.id, "write")
    assert task.status == "queued"
    db.update_task(task.id, status="planning", plan={"steps": ["inspect"]})
    updated = db.get_task(task.id)
    assert updated is not None
    assert updated.plan == {"steps": ["inspect"]}

    event = db.add_event(task.id, "pm", "plan_ready", "ready", {"ok": True})
    assert event["agent_id"] == "pm"
    assert db.list_events()[-1]["metadata"] == {"ok": True}

    approval = db.request_approval(task.id, "modify_project")
    resolved = db.resolve_approval(approval["id"], "approved", "tester")
    assert resolved is not None
    assert resolved["status"] == "approved"

    schedule = db.create_schedule("daily check", "inspect status", 60, project.id)
    assert schedule["enabled"] is True
    assert db.list_due_schedules(schedule["next_run_at"])[0]["id"] == schedule["id"]
    db.mark_schedule_ran(schedule["id"], 60)
    assert db.list_due_schedules(schedule["next_run_at"]) == []
    disabled = db.set_schedule_enabled(schedule["id"], False)
    assert disabled is not None
    assert disabled["enabled"] is False

    db.record_model_usage(
        "claude",
        "subpm-1",
        {"input_tokens": 120, "output_tokens": 30, "cost_usd": 0.01},
        "test",
    )
    quota = db.record_quota_snapshot(
        "claude", "weekly", 42.0, None, 36.0, "test"
    )
    usage = db.usage_summary()
    assert usage["today"]["calls"] == 1
    assert usage["today"]["input_tokens"] == 120
    assert quota["recommended_percent"] == 36.0
    assert usage["quotas"][0]["percent_used"] == 42.0
