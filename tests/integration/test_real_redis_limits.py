"""Black-box Redis validation. Run only against compose.redis-test.yml."""

import asyncio
import json
import os
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest
from redis.asyncio import Redis

from audit_copilot.agents import FixtureLLM
from audit_copilot.app import create_app
from audit_copilot.config import Settings
from audit_copilot.limits import DailySpendExceeded, RedisLimits, SpendPricingRequired
from audit_copilot.models import EvidenceReport
from audit_copilot.providers import LLM
from audit_copilot.retrieval import GeminiEmbedder

REDIS_URL = os.environ.get("COPILOT_TEST_REDIS_URL", "")
pytestmark = pytest.mark.skipif(not REDIS_URL, reason="run via scripts/run_redis_integration.sh")


class SlowFixtureLLM(FixtureLLM):
    async def generate(self, *args):
        # Hold the lease long enough to survive round-trip latency to a remote
        # Redis; the local compose Redis responds much faster.
        await asyncio.sleep(2.0)
        return await super().generate(*args)


def make_limits(client, prefix, **kwargs):
    return RedisLimits(client, prefix=f"redis-integration:{prefix}", **kwargs)


def payload():
    return {
        "cycle_id": "demo-cycle",
        "item_id": "demo-item",
        "question": "missing asset transfer custody human approval",
    }


async def post_investigation(app):
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": "Bearer demo"},
    ) as client:
        return await client.post("/api/investigations", json=payload())


async def test_concurrency_and_per_user_rate_limits_are_shared_across_app_instances(tmp_path):
    prefix = uuid4().hex
    redis_a = Redis.from_url(REDIS_URL, decode_responses=True)
    redis_b = Redis.from_url(REDIS_URL, decode_responses=True)
    limits_a = make_limits(redis_a, prefix, max_concurrent=1, per_user_starts=10)
    limits_b = make_limits(redis_b, prefix, max_concurrent=1, per_user_starts=10)
    app_a = create_app(
        Settings(state_path=str(tmp_path / "a.db")),
        limits=limits_a,
        llm_factory=SlowFixtureLLM,
    )
    app_b = create_app(
        Settings(state_path=str(tmp_path / "b.db")),
        limits=limits_b,
        llm_factory=SlowFixtureLLM,
    )
    try:
        results = await asyncio.gather(post_investigation(app_a), post_investigation(app_b))
        assert sorted(response.status_code for response in results) == [201, 429]
        blocked = next(response for response in results if response.status_code == 429)
        assert "concurrency" in blocked.json()["detail"].lower()
    finally:
        await redis_a.aclose()
        await redis_b.aclose()

    # A fresh app/client still sees the rate-window key written by the first instance.
    redis_c = Redis.from_url(REDIS_URL, decode_responses=True)
    redis_d = Redis.from_url(REDIS_URL, decode_responses=True)
    rate_a = make_limits(redis_c, f"{prefix}:rate", max_concurrent=4, per_user_starts=1)
    rate_b = make_limits(redis_d, f"{prefix}:rate", max_concurrent=4, per_user_starts=1)
    app_c = create_app(Settings(state_path=str(tmp_path / "c.db")), limits=rate_a)
    app_d = create_app(Settings(state_path=str(tmp_path / "d.db")), limits=rate_b)
    try:
        assert (await post_investigation(app_c)).status_code == 201
        response = await post_investigation(app_d)
        assert response.status_code == 429
        assert "per-user" in response.json()["detail"].lower()
    finally:
        await redis_c.aclose()
        await redis_d.aclose()


async def test_spend_reservation_and_settlement_survive_app_instance_restart():
    prefix = uuid4().hex
    redis_a = Redis.from_url(REDIS_URL, decode_responses=True)
    first = make_limits(redis_a, prefix, daily_spend_cap_usd=1.0)
    reservation = await first.reserve_daily_spend(0.70)
    await redis_a.aclose()  # simulate app process/client restart; Redis remains running

    redis_b = Redis.from_url(REDIS_URL, decode_responses=True)
    restarted = make_limits(redis_b, prefix, daily_spend_cap_usd=1.0)
    try:
        with pytest.raises(DailySpendExceeded):
            await restarted.reserve_daily_spend(0.40)
        await restarted.settle_daily_spend(reservation, 0.20)
        next_reservation = await restarted.reserve_daily_spend(0.40)
        assert next_reservation.micro_usd == 400_000
    finally:
        await redis_b.aclose()


async def test_embedding_spend_reservations_use_real_redis_and_block_before_http(monkeypatch):
    monkeypatch.setenv(
        "COPILOT_PRICES_JSON",
        json.dumps(
            {
                "gemini": {
                    "input_per_million": 0.30,
                    "output_per_million": 2.50,
                    # Deliberately high test-only rate so a tight cap blocks the call.
                    "embedding_input_per_million": 100,
                }
            }
        ),
    )
    prefix = f"redis-integration:{uuid4().hex}"
    redis_client = Redis.from_url(REDIS_URL, decode_responses=True)
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, json={"embeddings": [{"values": [3, 4, 0, 0]}]})

    try:
        tight = RedisLimits(redis_client, prefix=prefix, daily_spend_cap_usd=0.00001)
        blocked = GeminiEmbedder(
            "test-key",
            "gemini-embedding-001",
            4,
            transport=httpx.MockTransport(handler),
            retry_delay=0,
            spend_limiter=tight,
        )
        with pytest.raises(DailySpendExceeded):
            await blocked.embed(["alpha"])
        assert calls == []

        roomy = RedisLimits(redis_client, prefix=prefix, daily_spend_cap_usd=1.0)
        embedder = GeminiEmbedder(
            "test-key",
            "gemini-embedding-001",
            4,
            transport=httpx.MockTransport(handler),
            retry_delay=0,
            spend_limiter=roomy,
        )
        await embedder.embed(["alpha"])
        assert len(calls) == 1
        key = f"{prefix}:spend:{datetime.now(timezone.utc).strftime('%Y%m%d')}"
        charged = int(await redis_client.get(key) or 0)
        assert charged > 0
        assert embedder.usage[0]["cap_charged_usd"] == pytest.approx(charged / 1e6)
    finally:
        await redis_client.aclose()


async def test_real_redis_limits_fail_closed_without_verified_prices(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-only-mock")
    monkeypatch.delenv("COPILOT_PRICES_JSON", raising=False)
    redis_client = Redis.from_url(REDIS_URL, decode_responses=True)
    limits = make_limits(redis_client, uuid4().hex)
    provider_called = False

    def handler(_request):
        nonlocal provider_called
        provider_called = True
        return httpx.Response(200, json={})

    try:
        llm = LLM(
            Settings(),
            transport=httpx.MockTransport(handler),
            spend_limiter=limits,
        )
        with pytest.raises(SpendPricingRequired):
            await llm.generate("Evidence", [], EvidenceReport)
        assert not provider_called
    finally:
        await redis_client.aclose()
