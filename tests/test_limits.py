"""Unit tests using an in-memory Redis-script model; real Redis tests live in tests/integration."""

import time

import pytest

from audit_copilot.limits import (
    ACQUIRE_SCRIPT,
    RELEASE_SCRIPT,
    RESERVE_SPEND_SCRIPT,
    SETTLE_SPEND_SCRIPT,
    DailySpendExceeded,
    LimitExceeded,
    RedisLimits,
)


class ScriptModelRedis:
    """Minimal deterministic unit-test double; not an integration substitute."""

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
            current, requested, cap = self.values.get(key, 0), int(argv[0]), int(argv[1])
            if cap > 0 and current + requested > cap:
                return 0
            self.values[key] = current + requested
            return 1
        if script == SETTLE_SPEND_SCRIPT:
            key = keys[0]
            current = self.values[key] - int(argv[0]) + int(argv[1])
            self.values[key] = current
            return current
        raise AssertionError("Unexpected Redis script")


async def test_concurrency_and_user_rate_limit_script_model():
    shared = ScriptModelRedis()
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


async def test_spend_reservation_and_settlement_script_model():
    shared = ScriptModelRedis()
    first = RedisLimits(shared, daily_spend_cap_usd=1.0, prefix="spend")
    second = RedisLimits(shared, daily_spend_cap_usd=1.0, prefix="spend")
    reservation = await first.reserve_daily_spend(0.70)
    with pytest.raises(DailySpendExceeded):
        await second.reserve_daily_spend(0.40)
    await first.settle_daily_spend(reservation, 0.20)
    next_reservation = await second.reserve_daily_spend(0.40)
    assert next_reservation.micro_usd == 400_000


async def test_disabled_cap_still_records_spend():
    shared = ScriptModelRedis()
    limits = RedisLimits(shared, daily_spend_cap_usd=0.0, prefix="uncapped")
    reservation = await limits.reserve_daily_spend(5.0)
    assert reservation.micro_usd == 5_000_000
    await limits.settle_daily_spend(reservation, 4.25)
    assert list(shared.values.values()) == [4_250_000]
