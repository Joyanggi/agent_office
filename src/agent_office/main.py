from __future__ import annotations

import uvicorn

from .settings import Settings


def run() -> None:
    settings = Settings.load()
    uvicorn.run(
        "agent_office.api:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        access_log=False,
    )


if __name__ == "__main__":
    run()
