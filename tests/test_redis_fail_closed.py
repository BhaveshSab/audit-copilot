import httpx
from redis.asyncio import Redis

from audit_copilot.agents import FixtureLLM
from audit_copilot.app import create_app
from audit_copilot.config import Settings
from audit_copilot.limits import RedisLimits


async def test_live_redis_unavailable_fails_closed_before_model_call(tmp_path):
    unreachable = Redis.from_url(
        "redis://127.0.0.1:6399/0",
        decode_responses=True,
        socket_connect_timeout=0.2,
        socket_timeout=0.2,
    )
    limits = RedisLimits(unreachable, prefix="redis-down-unit-test")
    model_called = False

    class CountingFixture(FixtureLLM):
        async def generate(self, *args):
            nonlocal model_called
            model_called = True
            return await super().generate(*args)

    app = create_app(
        Settings(state_path=str(tmp_path / "redis-down.db")),
        limits=limits,
        llm_factory=CountingFixture,
    )
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            headers={"Authorization": "Bearer demo"},
        ) as client:
            response = await client.post(
                "/api/investigations",
                json={
                    "cycle_id": "demo-cycle",
                    "item_id": "demo-item",
                    "question": "custody review",
                },
            )
        assert response.status_code == 502
        assert not model_called
    finally:
        await unreachable.aclose()
