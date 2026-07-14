import asyncio

from agent_office.agent_pool import DynamicAgentPool


def test_dynamic_pool_allocates_concrete_instances_and_retains_subpm():
    async def scenario():
        agents = [
            {"id": "subpm-1", "kind": "subpm", "residency": "on_demand"},
            {"id": "subpm-2", "kind": "subpm", "residency": "on_demand"},
            {"id": "codex-1", "kind": "codex_worker", "residency": "on_demand"},
        ]
        pool = DynamicAgentPool(agents, 3)
        assert await pool.claim("subpm", "task-1") == "subpm-1"
        assert await pool.claim("subpm", "task-2") == "subpm-2"
        assert await pool.claim("codex_worker", "task-1") == "codex-1"
        assert pool.snapshot()["active_dynamic_agents"] == 3
        await pool.release("task-1", "codex_worker")
        assert pool.assigned("task-1", "subpm") == "subpm-1"
        await pool.release("task-1")
        await pool.release("task-2")
        assert pool.snapshot()["active_dynamic_agents"] == 0

    asyncio.run(scenario())
