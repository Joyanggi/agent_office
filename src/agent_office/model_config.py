from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List


MODEL_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$")

CLAUDE_MODELS: List[Dict[str, str]] = [
    {
        "id": "default",
        "label": "계정 기본값",
        "description": "Claude Code 계정의 기본 모델을 사용합니다.",
    },
    {
        "id": "haiku",
        "label": "Haiku",
        "description": "빠르고 사용량이 적어 반복 업무와 운영 역할에 적합합니다.",
    },
    {
        "id": "sonnet",
        "label": "Sonnet",
        "description": "속도와 성능의 균형이 좋아 계획과 조율에 적합합니다.",
    },
    {
        "id": "opus",
        "label": "Opus",
        "description": "복잡한 추론에 적합하지만 구독 사용량을 더 빠르게 소모할 수 있습니다.",
    },
]


class ModelConfigError(ValueError):
    pass


def _codex_home() -> Path:
    return Path(os.getenv("CODEX_HOME", str(Path.home() / ".codex"))).expanduser()


def _codex_default_model() -> str:
    config_path = _codex_home() / "config.toml"
    try:
        content = config_path.read_text(encoding="utf-8")
    except OSError:
        return ""
    match = re.search(r'^\s*model\s*=\s*["\']([^"\']+)["\']', content, re.MULTILINE)
    return match.group(1).strip() if match else ""


def _codex_cached_models() -> List[Dict[str, str]]:
    cache_path = _codex_home() / "models_cache.json"
    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    rows = payload.get("models", []) if isinstance(payload, dict) else []
    result: List[Dict[str, str]] = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or row.get("visibility") == "hide":
            continue
        model_id = str(row.get("slug") or "").strip()
        if not MODEL_ID_PATTERN.fullmatch(model_id) or model_id in seen:
            continue
        seen.add(model_id)
        result.append(
            {
                "id": model_id,
                "label": str(row.get("display_name") or model_id),
                "description": str(row.get("description") or "Codex 모델"),
            }
        )
    return result


def model_catalog(agents: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    agent_rows = list(agents)
    default_codex = _codex_default_model()
    default_label = "계정 기본값"
    if default_codex:
        default_label += f" ({default_codex})"
    codex_models = [
        {
            "id": "default",
            "label": default_label,
            "description": "Codex 앱/CLI의 현재 기본 모델을 사용합니다.",
        },
        *_codex_cached_models(),
    ]
    providers = {
        "claude": {
            "label": "Claude Code Pro",
            "models": CLAUDE_MODELS,
            "note": "상주 직원은 변경 시 대기 세션만 재시작되며 다음 대화부터 새 모델을 사용합니다.",
        },
        "codex": {
            "label": "Codex · ChatGPT Plus",
            "models": codex_models,
            "note": "Codex Worker는 호출형이므로 다음 구현 업무부터 새 모델을 사용합니다.",
            "default_model": default_codex,
        },
    }
    return {
        "providers": providers,
        "assignments": [
            {
                "agent_id": str(agent["id"]),
                "provider": str(agent.get("provider") or "claude"),
                "model": str(agent.get("model") or "default"),
            }
            for agent in agent_rows
        ],
    }


def model_label(provider: str, model: str, agents: Iterable[Dict[str, Any]]) -> str:
    catalog = model_catalog(agents)
    options = catalog["providers"].get(provider, {}).get("models", [])
    match = next((item for item in options if item["id"] == model), None)
    return str(match["label"] if match else model)


def persist_agent_model(
    root: Path,
    agents: List[Dict[str, Any]],
    agent_id: str,
    model: str,
) -> Dict[str, Any]:
    model = model.strip()
    if not MODEL_ID_PATTERN.fullmatch(model):
        raise ModelConfigError("모델 ID 형식이 올바르지 않습니다.")
    agent = next((item for item in agents if str(item.get("id")) == agent_id), None)
    if agent is None:
        raise ModelConfigError("에이전트를 찾지 못했습니다.")
    provider = str(agent.get("provider") or "claude")
    catalog = model_catalog(agents)
    allowed = {
        str(option["id"])
        for option in catalog["providers"].get(provider, {}).get("models", [])
    }
    if model not in allowed:
        raise ModelConfigError("현재 설치된 CLI에서 선택할 수 없는 모델입니다.")

    config_path = root / "config" / "agents.json"
    try:
        stored = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelConfigError("에이전트 설정 파일을 읽을 수 없습니다.") from exc
    if not isinstance(stored, list):
        raise ModelConfigError("에이전트 설정 파일 형식이 올바르지 않습니다.")
    stored_agent = next(
        (item for item in stored if isinstance(item, dict) and str(item.get("id")) == agent_id),
        None,
    )
    if stored_agent is None:
        raise ModelConfigError("저장할 에이전트 설정을 찾지 못했습니다.")

    label = model_label(provider, model, agents)
    engine_prefix = "Claude Code Pro" if provider == "claude" else "Codex Plus"
    # Keep the persisted engine label stable when the user follows the account
    # default. The concrete Codex default is still shown live in the selector,
    # and may change independently in ~/.codex/config.toml.
    engine_label = "계정 기본값" if model == "default" else label
    engine = f"{engine_prefix} · {engine_label}"
    stored_agent["model"] = model
    stored_agent["engine"] = engine
    temporary = config_path.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(stored, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(config_path)

    # All runtime registries hold references to these same dictionaries, so an
    # in-place update takes effect for the next provider call without rebuilding
    # the FastAPI application.
    agent["model"] = model
    agent["engine"] = engine
    return agent
