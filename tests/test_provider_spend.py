import json

import httpx
import pytest

from audit_copilot.config import Settings
from audit_copilot.limits import DailySpendExceeded, SpendPricingRequired
from audit_copilot.models import EvidenceReport
from audit_copilot.providers import LLM
from audit_copilot.retrieval import EmbeddingProviderError, GeminiEmbedder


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


class ExhaustedSpendLimiter:
    async def reserve_daily_spend(self, estimate):
        raise DailySpendExceeded("Daily provider spend cap reached")

    async def settle_daily_spend(self, reservation, actual):
        raise AssertionError("No reservation should exist")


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


GEMINI_PRICES = json.dumps(
    {
        "gemini": {
            "input_per_million": 0.30,
            "output_per_million": 2.50,
            "embedding_input_per_million": 0.15,
        }
    }
)


async def test_gemini_embedding_reserves_and_charges_full_reservation(monkeypatch):
    monkeypatch.setenv("COPILOT_PRICES_JSON", GEMINI_PRICES)
    limiter = RecordingSpendLimiter()
    requests = []

    def handle(request):
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "embeddings": [
                    {"values": [3, 4, 0, 0]},
                    {"values": [0, 5, 0, 0]},
                ]
            },
        )

    embedder = GeminiEmbedder(
        "test-key",
        "gemini-embedding-001",
        4,
        transport=httpx.MockTransport(handle),
        retry_delay=0,
        spend_limiter=limiter,
    )
    vectors = await embedder.embed(["alpha", "beta"], task_type="document")
    assert len(vectors) == 2
    assert len(requests) == 1
    assert len(limiter.reservations) == 1
    assert limiter.reservations[0].micro_usd > 0
    assert limiter.settlements == [(limiter.reservations[0], None)]
    entry = embedder.usage[0]
    assert entry["provider"] == "gemini"
    assert entry["model"] == "gemini-embedding-001"
    assert entry["outcome"] == "response_received"
    assert entry["tokens"] is None
    assert entry["cost_usd"] is None
    assert entry["cap_charged_usd"] == limiter.reservations[0].micro_usd / 1_000_000


async def test_embedding_spend_fails_closed_before_request(monkeypatch):
    called = False

    def handle(_request):
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    monkeypatch.setenv("COPILOT_PRICES_JSON", GEMINI_PRICES)
    embedder = GeminiEmbedder(
        "test-key",
        "gemini-3.5-flash-lite",
        4,
        transport=httpx.MockTransport(handle),
        retry_delay=0,
        spend_limiter=ExhaustedSpendLimiter(),
    )
    with pytest.raises(DailySpendExceeded):
        await embedder.embed(["alpha"])
    assert not called

    monkeypatch.setenv(
        "COPILOT_PRICES_JSON",
        json.dumps({"gemini": {"input_per_million": 0.30, "output_per_million": 2.50}}),
    )
    embedder = GeminiEmbedder(
        "test-key",
        "gemini-embedding-001",
        4,
        transport=httpx.MockTransport(handle),
        retry_delay=0,
        spend_limiter=RecordingSpendLimiter(),
    )
    with pytest.raises(SpendPricingRequired, match="embedding"):
        await embedder.embed(["alpha"])
    assert not called


async def test_gemini_embedding_429_retains_full_reservation_and_stops(monkeypatch):
    monkeypatch.setenv("COPILOT_PRICES_JSON", GEMINI_PRICES)
    limiter = RecordingSpendLimiter()
    calls = []

    def handle(request):
        calls.append(request.url.path)
        return httpx.Response(429, json={"error": "quota exhausted"})

    embedder = GeminiEmbedder(
        "test-key",
        "gemini-embedding-001",
        4,
        transport=httpx.MockTransport(handle),
        retry_delay=0,
        spend_limiter=limiter,
    )
    with pytest.raises(EmbeddingProviderError, match="HTTP 429"):
        await embedder.embed(["alpha"])
    assert len(calls) == 1
    assert len(limiter.reservations) == 1
    assert limiter.settlements == [(limiter.reservations[0], None)]
    assert embedder.usage[0]["outcome"] == "http_error"
    assert embedder.usage[0]["status"] == 429
