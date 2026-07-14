from __future__ import annotations

import asyncio
import json
import re
import shlex
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .db import Database
from .models import Project
from .settings import Settings


class ProjectError(RuntimeError):
    pass


def _run_readonly(args: List[str], cwd: Path) -> str:
    completed = subprocess.run(
        args,
        cwd=str(cwd),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=20,
        check=False,
    )
    if completed.returncode != 0:
        return ""
    return completed.stdout.strip()


def _safe_name(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip()).strip("-.")
    return cleaned[:60] or "project"


def detect_commands(path: Path) -> Tuple[List[str], List[str]]:
    build: List[str] = []
    test: List[str] = []
    if (path / "gradlew").exists():
        build.append("./gradlew build")
        test.append("./gradlew test")
    elif (path / "pom.xml").exists():
        build.append("./mvnw package" if (path / "mvnw").exists() else "mvn package")
        test.append("./mvnw test" if (path / "mvnw").exists() else "mvn test")
    if (path / "package.json").exists():
        package_manager = "pnpm" if (path / "pnpm-lock.yaml").exists() else "npm"
        try:
            package = json.loads((path / "package.json").read_text(encoding="utf-8"))
            scripts = package.get("scripts", {})
        except (OSError, json.JSONDecodeError):
            scripts = {}
        if "build" in scripts:
            build.append(f"{package_manager} run build")
        if "test" in scripts:
            test.append(f"{package_manager} test")
    if (path / "pyproject.toml").exists() or (path / "pytest.ini").exists():
        test.append("python -m pytest")
    if (path / "Cargo.toml").exists():
        build.append("cargo build")
        test.append("cargo test")
    if (path / "go.mod").exists():
        build.append("go build ./...")
        test.append("go test ./...")
    return list(dict.fromkeys(build)), list(dict.fromkeys(test))


def inspect_project(path_value: str, name: Optional[str] = None) -> Project:
    path = Path(path_value).expanduser().resolve()
    if not path.is_dir():
        raise ProjectError(f"프로젝트 경로가 존재하지 않습니다: {path}")
    git_root = _run_readonly(["git", "rev-parse", "--show-toplevel"], path)
    if not git_root:
        raise ProjectError("현재 버전은 안전한 작업 격리를 위해 Git 프로젝트만 등록합니다.")
    root = Path(git_root).resolve()
    current_branch = _run_readonly(["git", "branch", "--show-current"], root)
    remote_head = _run_readonly(
        ["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], root
    )
    if remote_head.startswith("origin/"):
        default_branch = remote_head.split("/", 1)[1]
    else:
        candidates = _run_readonly(["git", "branch", "--format=%(refname:short)"], root)
        branch_names = set(candidates.splitlines())
        default_branch = "main" if "main" in branch_names else "develop" if "develop" in branch_names else current_branch or "main"
    build, test = detect_commands(root)
    return Project(
        id=str(uuid.uuid4()),
        name=_safe_name(name or root.name),
        path=str(root),
        default_branch=default_branch,
        build_commands=build,
        test_commands=test,
        allowed_paths=["."],
        read_only=False,
    )


class ProjectRegistry:
    def __init__(self, db: Database):
        self.db = db

    async def register(self, path: str, name: Optional[str] = None) -> Project:
        project = await asyncio.to_thread(inspect_project, path, name)
        return await asyncio.to_thread(self.db.register_project, project)


class WorktreeManager:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.settings.worktree_root.mkdir(parents=True, exist_ok=True)

    async def prepare(self, project: Project, task_id: str) -> Tuple[Path, str]:
        if project.read_only:
            raise ProjectError("읽기 전용 프로젝트에는 변경 작업을 실행할 수 없습니다.")
        short_id = task_id.split("-", 1)[0]
        branch = f"agent/task-{short_id}"
        destination = (
            self.settings.worktree_root / _safe_name(project.name) / short_id
        ).resolve()
        if destination.exists():
            return destination, branch
        destination.parent.mkdir(parents=True, exist_ok=True)
        command = [
            "git",
            "-C",
            project.path,
            "worktree",
            "add",
            "-b",
            branch,
            str(destination),
            project.default_branch,
        ]
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        if process.returncode != 0:
            message = (stderr or stdout).decode(errors="replace").strip()
            raise ProjectError(f"Git worktree 생성 실패: {message}")
        return destination, branch

    async def command(
        self, command: str, cwd: Path, timeout: int
    ) -> Dict[str, Any]:
        args = shlex.split(command)
        if not args:
            raise ProjectError("빈 검증 명령은 실행할 수 없습니다.")
        executable = shutil.which(args[0], path=None)
        if executable is None and not (cwd / args[0]).exists():
            raise ProjectError(f"실행 파일을 찾지 못했습니다: {args[0]}")
        process = await asyncio.create_subprocess_exec(
            *args,
            cwd=str(cwd),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        try:
            stdout, _ = await asyncio.wait_for(process.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            process.terminate()
            await process.wait()
            raise ProjectError(f"검증 명령 시간 초과: {command}")
        output = stdout.decode(errors="replace")[-12000:]
        return {
            "command": command,
            "returncode": process.returncode,
            "output": output,
        }
