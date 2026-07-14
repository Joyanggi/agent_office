import json
from pathlib import Path

import pytest

from agent_office.model_config import (
    ModelConfigError,
    model_catalog,
    persist_agent_model,
)


def roster():
    return [
        {
            "id": "chief",
            "name": "Master Staff",
            "provider": "claude",
            "model": "sonnet",
            "engine": "Claude Code Pro · Sonnet",
            "residency": "resident",
        },
        {
            "id": "codex-1",
            "name": "Codex Worker 1",
            "provider": "codex",
            "model": "default",
            "engine": "Codex Plus · account default",
            "residency": "on_demand",
        },
    ]


def test_catalog_reads_visible_codex_models(monkeypatch, tmp_path: Path):
    codex_home = tmp_path / "codex"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text('model = "gpt-test-fast"\n', encoding="utf-8")
    (codex_home / "models_cache.json").write_text(
        json.dumps(
            {
                "models": [
                    {
                        "slug": "gpt-test-fast",
                        "display_name": "GPT Test Fast",
                        "description": "fast",
                        "visibility": "list",
                    },
                    {
                        "slug": "hidden-review",
                        "display_name": "Hidden",
                        "visibility": "hide",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    catalog = model_catalog(roster())
    codex = catalog["providers"]["codex"]
    assert codex["default_model"] == "gpt-test-fast"
    assert [item["id"] for item in codex["models"]] == [
        "default",
        "gpt-test-fast",
    ]
    assert "gpt-test-fast" in codex["models"][0]["label"]


def test_persist_agent_model_updates_file_and_live_profile(
    monkeypatch, tmp_path: Path
):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "missing-codex-home"))
    agents = roster()
    config = tmp_path / "config"
    config.mkdir()
    (config / "agents.json").write_text(
        json.dumps(agents, ensure_ascii=False), encoding="utf-8"
    )
    updated = persist_agent_model(tmp_path, agents, "chief", "haiku")
    stored = json.loads((config / "agents.json").read_text(encoding="utf-8"))
    assert updated["model"] == "haiku"
    assert updated["engine"] == "Claude Code Pro · Haiku"
    assert stored[0]["model"] == "haiku"
    assert stored[0]["engine"] == "Claude Code Pro · Haiku"


def test_persist_default_model_keeps_stable_engine_label(
    monkeypatch, tmp_path: Path
):
    codex_home = tmp_path / "codex"
    codex_home.mkdir()
    (codex_home / "config.toml").write_text(
        'model = "gpt-test-fast"\n', encoding="utf-8"
    )
    agents = roster()
    config = tmp_path / "config"
    config.mkdir()
    (config / "agents.json").write_text(
        json.dumps(agents, ensure_ascii=False), encoding="utf-8"
    )
    updated = persist_agent_model(tmp_path, agents, "codex-1", "default")
    stored = json.loads((config / "agents.json").read_text(encoding="utf-8"))
    assert updated["engine"] == "Codex Plus · 계정 기본값"
    assert stored[1]["engine"] == "Codex Plus · 계정 기본값"


def test_persist_agent_model_rejects_unavailable_model(
    monkeypatch, tmp_path: Path
):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "missing-codex-home"))
    agents = roster()
    config = tmp_path / "config"
    config.mkdir()
    (config / "agents.json").write_text(json.dumps(agents), encoding="utf-8")
    with pytest.raises(ModelConfigError, match="선택할 수 없는"):
        persist_agent_model(tmp_path, agents, "codex-1", "made-up-model")
