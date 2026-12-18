"""Redis-backed atomic concurrency, per-user rate, and daily spend limits."""

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from math import ceil
from uuid import uuid4


ACQUIRE_SCRIPT = """
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local lease_ms = tonumber(ARGV[4])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now)
redis.call('ZREMRANGEBYSCORE', KEYS[2], '-inf', now - tonumber(ARGV[3]))
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then return -1 end
if redis.call('ZCARD', KEYS[2]) >= tonumber(ARGV[2]) then return -2 end
redis.call('ZADD', KEYS[1], now + lease_ms, ARGV[5])
redis.call('ZADD', KEYS[2], now, ARGV[5])
redis.call('PEXPIRE', KEYS[1], lease_ms + 1000)
redis.call('PEXPIRE', KEYS[2], tonumber(ARGV[3]) + 1000)
return 1
"""

RELEASE_SCRIPT = "return redis.call('ZREM', KEYS[1], ARGV[1])"

RESERVE_SPEND_SCRIPT = """
local current = tonumber(redis.call('GET', KEYS[1]) or '0')
local requested = tonumber(ARGV[1])
local cap = tonumber(ARGV[2])
if cap > 0 and current + requested > cap then return 0 end
redis.call('INCRBY', KEYS[1], requested)
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3]))
return 1
"""

SETTLE_SPEND_SCRIPT = """
local reserved = tonumber(ARGV[1])
local actual = tonumber(ARGV[2])
redis.call('DECRBY', KEYS[1], reserved)
redis.call('INCRBY', KEYS[1], actual)
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[3]))
return tonumber(redis.call('GET', KEYS[1]))
"""


class LimitExceeded(Exception):
    pass


class DailySpendExceeded(Exception):
    pass


class SpendPricingRequired(Exception):
    pass


@dataclass(frozen=True)
class SpendReservation:
    key: str
    micro_usd: int


class RedisLimits:
    """Requires a shared Redis primary; all scripts execute atomically there."""

    def __init__(
        self,
        client,
        *,
        max_concurrent=4,
        per_user_starts=10,
        rate_window_seconds=60,
        lease_seconds=120,
        daily_spend_cap_usd=0.0,
        prefix="audit-copilot",
    ):
        self.client = client
        self.max_concurrent = max_concurrent
        self.per_user_starts = per_user_starts
        self.rate_window_ms = rate_window_seconds * 1000
        self.lease_ms = lease_seconds * 1000
        # 0 disables enforcement; spend is still recorded for observability.
        self.daily_cap_micro_usd = max(0, int(daily_spend_cap_usd * 1_000_000))
        self.prefix = prefix

    async def acquire(self, user_id):
        lease = uuid4().hex
        user_hash = sha256(str(user_id).encode()).hexdigest()
        result = await self.client.eval(
            ACQUIRE_SCRIPT,
            2,
            f"{self.prefix}:active",
            f"{self.prefix}:rate:{user_hash}",
            self.max_concurrent,
            self.per_user_starts,
            self.rate_window_ms,
            self.lease_ms,
            lease,
        )
        if int(result) == -1:
            raise LimitExceeded("Investigation concurrency budget exhausted")
        if int(result) == -2:
            raise LimitExceeded("Per-user investigation budget exhausted")
        return lease

    async def release(self, user_id, lease):
        await self.client.eval(
            RELEASE_SCRIPT, 1, f"{self.prefix}:active", lease
        )

    async def reserve_daily_spend(self, estimated_usd):
        if estimated_usd <= 0:
            raise ValueError("Spend reservation must be positive")
        day = datetime.now(timezone.utc).strftime("%Y%m%d")
        key = f"{self.prefix}:spend:{day}"
        micros = max(1, ceil(estimated_usd * 1_000_000))
        reserved = await self.client.eval(
            RESERVE_SPEND_SCRIPT,
            1,
            key,
            micros,
            self.daily_cap_micro_usd,
            172800,
        )
        if int(reserved) != 1:
            raise DailySpendExceeded("Daily provider spend cap reached")
        return SpendReservation(key=key, micro_usd=micros)

    async def settle_daily_spend(self, reservation, actual_usd):
        # Unknown usage is charged against the full reservation, not treated as $0.
        actual = reservation.micro_usd if actual_usd is None else max(0, ceil(actual_usd * 1_000_000))
        return await self.client.eval(
            SETTLE_SPEND_SCRIPT,
            1,
            reservation.key,
            reservation.micro_usd,
            actual,
            172800,
        )


class LocalDemoLimits:
    """Single-process limiter for synthetic demo only; never used in live mode."""

    def __init__(self, max_concurrent=4, per_user_starts=10):
        import asyncio
        import time

        self.max_concurrent = max_concurrent
        self.per_user_starts = per_user_starts
        self.active = set()
        self.recent = {}
        self.lock = asyncio.Lock()
        self.clock = time.monotonic

    async def acquire(self, user_id):
        async with self.lock:
            now = self.clock()
            times = [t for t in self.recent.get(user_id, []) if now - t < 60]
            if len(self.active) >= self.max_concurrent:
                raise LimitExceeded("Investigation concurrency budget exhausted")
            if len(times) >= self.per_user_starts:
                raise LimitExceeded("Per-user investigation budget exhausted")
            lease = uuid4().hex
            self.active.add(lease)
            self.recent[user_id] = times + [now]
            return lease

    async def release(self, user_id, lease):
        async with self.lock:
            self.active.discard(lease)
