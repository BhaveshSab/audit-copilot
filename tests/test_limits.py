import time

import pytest

from audit_copilot.app import create_app
from audit_copilot.config import Settings
from audit_copilot.limits import (
    ACQUIRE_SCRIPT,
    RELEASE_SCRIPT,
    RESERVE_SPEND_SCRIPT,
    SETTLE_SPEND_SCRIPT,
    DailySpendExceeded,
    LimitExceeded,
    RedisLimits,
)


class SharedFakeRedis:
    """Atomic shared fake used to model two independent app instances."""

    def __init__(self):
        self.zsets = {}
        self.values = {}

    async def eval(self, script, numkeys, *args):
        keys = args[:numkeys]
        argv = args[numkeys:]
        if script == ACQUIRE_SCRIPT:
            active, rate = keys
            max_active, max_user, window_ms, lease_ms, member = argv
            now = int(time.time() * 1000)
            az = self.zsets.setdefault(active, {})
            rz = self.zsets.setdefault(rate, {})
            self.zsets[active] = {m: s for m, s in az.items() if s > now}
            self.zsets[rate] = {m: s for m, s in rz.items() if s > now - int(window_ms)}
            if len(self.zsets[active]) >= int(max_active):
                return -1
            if len(self.zsets[rate]) >= int(max_user):
                return -2
            self.zsets[active][member] = now + int(lease_ms)
            self.zsets[rate][member] = now
            return 1
        if script == RELEASE_SCRIPT:
            return int(self.zsets.get(keys[0], {}).pop(argv[0], None) is not None)
        if script == RESERVE_SPEND_SCRIPT:
            key = keys[0]
            current, requested, cap, _ttl = self.values.get(key, 0), int(argv[0]), int(argv[1]), int(argv[2])
            if current + requested > cap:
                return 0
            self.values[key] = current + requested
            return 1
        if script == SETTLE_SPEND_SCRIPT:
            key = keys[0]
            current = self.values[key] - int(argv[0]) + int(argv[1])
            self.values[key] = current
            return current
        raise AssertionError("Unexpected Redis script")


async def test_two_instances_share_concurrency_and_per_user_rate_limits():
    shared = SharedFakeRedis()
    first = RedisLimits(shared, max_concurrent=1, per_user_starts=1, prefix="shared")
    second = RedisLimits(shared, max_concurrent=1, per_user_starts=1, prefix="shared")
    lease = await first.acquire("reviewer-1")
    with pytest.raises(LimitExceeded, match="concurrency"):
        await second.acquire("reviewer-2")
    await first.release("reviewer-1", lease)
    with pytest.raises(LimitExceeded, match="Per-user"):
        await second.acquire("reviewer-1")
    lease2 = await second.acquire("reviewer-2")
    await second.release("reviewer-2", lease2)


async def test_two_app_instances_share_start_limits(tmp_path):
    from httpx import ASGITransport, AsyncClient

    shared = SharedFakeRedis()
    first = RedisLimits(shared, max_concurrent=1, per_user_starts=1, prefix="apps")
    second = RedisLimits(shared, max_concurrent=1, per_user_starts=1, prefix="apps")
    settings1 = Settings(state_path=str(tmp_path / "first.db"))
    settings2 = Settings(state_path=str(tmp_path / "second.db"))
    app1 = create_app(settings1, limits=first)
    app2 = create_app(settings2, limits=second)
    payload = {
        "cycle_id": "demo-cycle",
        "item_id": "demo-item",
        "question": "missing asset transfer custody human approval",
    }
    async with AsyncClient(transport=ASGITransport(app=app1), base_url="http://one", headers={"Authorization": "Bearer demo"}) as c1:
        response1 = await c1.post("/api/investigations", json=payload)
    async with AsyncClient(transport=ASGITransport(app=app2), base_url="http://two", headers={"Authorization": "Bearer demo"}) as c2:
        response2 = await c2.post("/api/investigations", json=payload)
    assert response1.status_code == 201
    assert response2.status_code == 429
    assert "Per-user" in response2.json()["detail"]


async def test_two_instances_share_daily_spend_reservations_and_token_settlement():

    shared = SharedFakeRedis()
    first = RedisLimits(shared, daily_spend_cap_usd=1.0, prefix="spend")
    second = RedisLimits(shared, daily_spend_cap_usd=1.0, prefix="spend")
    reservation = await first.reserve_daily_spend(0.70)
    with pytest.raises(DailySpendExceeded):
        await second.reserve_daily_spend(0.40)
    await first.settle_daily_spend(reservation, 0.20)
    next_reservation = await second.reserve_daily_spend(0.40)
    assert next_reservation.micro_usd == 400_000
