import json

import httpx
import pytest

from audit_copilot.config import Settings
from audit_copilot.limits import SpendPricingRequired
from audit_copilot.models import EvidenceReport
from audit_copilot.providers import LLM


class RecordingSpendLimiter:
    def __init__(self):
        self.reservations = []
        self.settlements = []

    async def reserve_daily_spend(self, estimate):
        from audit_copilot.limits import SpendReservation

        reservation = SpendReservation("test-day", max(1, round(estimate * 1_000_000)))
        self.reservations.append(reservation)
        return reservation

    async def settle_daily_spend(self, reservation, actual):
        self.settlements.append((reservation, actual))


async def test_live_call_reserves_then_settles_from_token_usage(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "mock-only")
    monkeypatch.setenv(
        "COPILOT_PRICES_JSON",
        json.dumps({"openai": {"input_per_million": 1, "output_per_million": 2}}),
    )
    limiter = RecordingSpendLimiter()

    def handle(_request):
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"facts":[],"summary":"ok"}'}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            },
        )

    llm = LLM(Settings(), transport=httpx.MockTransport(handle), spend_limiter=limiter)
    assert (await llm.generate("Evidence", [], EvidenceReport)).summary == "ok"
    assert len(limiter.reservations) == 1
    assert limiter.settlements == [(limiter.reservations[0], 0.0002)]
    assert llm.budget.usage[0]["reserved_cost_usd"] > 0


async def test_invalid_token_usage_is_charged_at_full_reservation(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "mock-only")
    monkeypatch.setenv(
        "COPILOT_PRICES_JSON",
        json.dumps({"openai": {"input_per_million": 1, "output_per_million": 2}}),
    )
    limiter = RecordingSpendLimiter()

    def handle(_request):
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"facts":[],"summary":"ok"}'}}],
                "usage": {"prompt_tokens": -1, "completion_tokens": 50},
            },
        )

    llm = LLM(Settings(), transport=httpx.MockTransport(handle), spend_limiter=limiter)
    await llm.generate("Evidence", [], EvidenceReport)
    assert limiter.settlements == [(limiter.reservations[0], None)]


async def test_missing_verified_prices_fail_before_provider_request(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "mock-only")
    monkeypatch.delenv("COPILOT_PRICES_JSON", raising=False)
    called = False

    def handle(_request):
        nonlocal called
        called = True
        return httpx.Response(500)

    llm = LLM(
        Settings(),
        transport=httpx.MockTransport(handle),
        spend_limiter=RecordingSpendLimiter(),
    )
    with pytest.raises(SpendPricingRequired):
        await llm.generate("Evidence", [], EvidenceReport)
    assert not called
