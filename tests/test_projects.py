import json
import subprocess
from pathlib import Path

from agent_office.projects import inspect_project


def test_inspect_project_detects_generic_node_commands(tmp_path: Path):
    repo = tmp_path / "web-app"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    (repo / "package.json").write_text(
        json.dumps({"scripts": {"build": "vite build", "test": "vitest run"}}),
        encoding="utf-8",
    )
    project = inspect_project(str(repo))
    assert project.name == "web-app"
    assert project.default_branch == "main"
    assert project.build_commands == ["npm run build"]
    assert project.test_commands == ["npm test"]


def test_inspect_project_detects_gradle(tmp_path: Path):
    repo = tmp_path / "service"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "develop"], cwd=repo, check=True, capture_output=True)
    wrapper = repo / "gradlew"
    wrapper.write_text("#!/bin/sh\n", encoding="utf-8")
    project = inspect_project(str(repo))
    assert project.build_commands == ["./gradlew build"]
    assert project.test_commands == ["./gradlew test"]
