import json
from pathlib import Path


def test_roster_has_five_residents_and_seven_concrete_dynamic_sessions():
    root = Path(__file__).resolve().parents[1]
    agents = json.loads((root / "config" / "agents.json").read_text(encoding="utf-8"))
    assert [agent["id"] for agent in agents[:5]] == [
        "chief", "finance", "pm", "system", "agency"
    ]
    assert sum(agent["residency"] == "resident" for agent in agents) == 5
    assert sum(agent["residency"] == "on_demand" for agent in agents) == 7
    assert [agent.get("kind") for agent in agents[5:]] == [
        "subpm", "subpm", "subpm", "subpm",
        "codex_worker", "codex_worker", "dispatch_bot",
    ]
    assert {agent["model"] for agent in agents} == {"sonnet", "haiku", "default"}
    assert all("fable" not in agent["engine"].lower() for agent in agents)
