import pytest

from audit_copilot.agents import investigate
from audit_copilot.demo import DemoAssetFlow
from audit_copilot.models import Clause, Investigate
from audit_copilot.retrieval import DemoRetrieval


ARGS = Investigate(cycle_id="demo-cycle", item_id="demo-item", question="missing asset custody")


class CountingLLM:
    def __init__(self):
        self.calls = 0

    async def generate(self, *args):
        self.calls += 1
        raise AssertionError("pre-model refusal must not call an LLM")


class EmptyRetrieval:
    async def search(self, query, limit=5):
        return []


class LowScoreRetrieval:
    async def search(self, query, limit=5):
        return [Clause(id="low", title="noise", text="noise", source="fixture", relevance=0.1)]


class EmptyGateway:
    async def tool(self, name, args):
        return {"items": []} if name in {"get_allocation_history", "get_activity"} else {}


class MissingPolicyContextGateway(DemoAssetFlow):
    async def tool(self, name, args):
        data = await super().tool(name, args)
        if name == "get_audit_item":
            data = {key: value for key, value in data.items() if key not in {"department", "jurisdiction", "auditDate"}}
        return data


class ConflictingGateway(DemoAssetFlow):
    async def tool(self, name, args):
        data = await super().tool(name, args)
        if name == "get_activity":
            data = {"items": [{"id": "demo-asset", "status": "DISPOSED"}]}
        return data


@pytest.mark.parametrize(
    ("gateway", "retrieval", "reason"),
    [
        (DemoAssetFlow, EmptyRetrieval, "low_relevance"),
        (DemoAssetFlow, LowScoreRetrieval, "low_relevance"),
        (MissingPolicyContextGateway, DemoRetrieval, "missing_policy_context"),
        (EmptyGateway, DemoRetrieval, "empty_evidence"),
        (ConflictingGateway, DemoRetrieval, "conflicting_evidence"),
    ],
)
async def test_refusal_gate_runs_before_any_model(gateway, retrieval, reason):
    llm = CountingLLM()
    result = await investigate(ARGS, gateway(), retrieval(), llm, relevance_threshold=0.45)
    assert result["finding"]["refused"] is True
    assert result["finding"]["category"] == "insufficient_evidence"
    assert result["finding"]["refusal_reason"] == reason
    assert llm.calls == 0


async def test_configured_threshold_controls_pre_model_gate():
    from audit_copilot.agents import FixtureLLM

    class BorderlineRetrieval:
        async def search(self, query, limit=5):
            return [Clause(
                id="borderline", title="custody", text="human review", source="fixture",
                relevance=0.4, department="ALL", jurisdiction="ALL",
                effective_from="2020-01-01", effective_to=None,
            )]

    accepted = await investigate(
        ARGS, DemoAssetFlow(), BorderlineRetrieval(), FixtureLLM(), relevance_threshold=0.3
    )
    refused = await investigate(
        ARGS, DemoAssetFlow(), BorderlineRetrieval(), FixtureLLM(), relevance_threshold=0.5
    )
    assert accepted["finding"]["refused"] is False
    assert refused["finding"]["refusal_reason"] == "low_relevance"


async def test_ten_unknown_fixture_questions_refuse_before_model():
    import json
    from audit_copilot.evaluate import CaseGateway, ROOT

    cases = json.loads((ROOT / "evals/cases.json").read_text())
    base = cases[0]
    questions = json.loads((ROOT / "evals/refusals.json").read_text())
    llm = CountingLLM()
    outcomes = []
    for question in questions:
        result = await investigate(
            ARGS.model_copy(update={"question": question["question"]}),
            CaseGateway(base), DemoRetrieval(), llm,
        )
        outcomes.append(result["finding"]["refused"])
    assert len(outcomes) == 10 and all(outcomes)
    assert llm.calls == 0
