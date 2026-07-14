#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio

from agent_office.db import Database
from agent_office.projects import ProjectRegistry
from agent_office.settings import Settings


async def main() -> None:
    parser = argparse.ArgumentParser(description="Register any Git project in Agent Office")
    parser.add_argument("path")
    parser.add_argument("--name")
    args = parser.parse_args()
    settings = Settings.load()
    project = await ProjectRegistry(Database(settings.database_path)).register(
        args.path, args.name
    )
    print(f"registered: {project.name} ({project.path})")
    print(f"default branch: {project.default_branch}")
    print(f"test commands: {project.test_commands}")
    print(f"build commands: {project.build_commands}")


if __name__ == "__main__":
    asyncio.run(main())
