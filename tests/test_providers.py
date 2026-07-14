import asyncio

from agent_office.providers import (
    SharedModelRuntime,
    _extract_codex_jsonl,
    _extract_json,
)


def test_extract_json_from_claude_result_envelope():
    value = '{"result":"{\\"summary\\":\\"ok\\",\\"steps\\":[]}"}'
    assert _extract_json(value) == {"summary": "ok", "steps": []}


def test_extract_codex_jsonl_nested_agent_message_and_usage():
    value = "\n".join(
        [
            '{"type":"thread.started","thread_id":"thread-1"}',
            '{"type":"item.completed","item":{"type":"agent_message","text":"연결됐습니다."}}',
            '{"type":"turn.completed","usage":{"input_tokens":12,"cached_input_tokens":4,"output_tokens":3}}',
        ]
    )
    parsed = _extract_codex_jsonl(value)
    assert parsed["summary"] == "연결됐습니다."
    assert parsed["event_count"] == 3
    assert parsed["_usage"] == {"input_tokens": 12, "output_tokens": 3}


def test_shared_runtime_tracks_each_active_agent_job():
    async def scenario():
        runtime = SharedModelRuntime(3)
        assert runtime.snapshot()["active_jobs"] == 0
        async with runtime.slot("claude", "planning", "subpm"):
            snapshot = runtime.snapshot()
            assert snapshot["capacity"] == 3
            assert snapshot["active_jobs"] == 1
            assert snapshot["active_provider"] == "claude"
            assert snapshot["active_role"] == "planning"
            assert snapshot["jobs"][0]["agent_id"] == "subpm"
        assert runtime.snapshot()["active_jobs"] == 0

    asyncio.run(scenario())
