import pytest

from audit_copilot.agents import (
    Adjudicator,
    DiscrepancyAnalyst,
    EvidenceAgent,
    FixtureLLM,
    PolicyAgent,
    ReviewPacketAgent,
    RoleRefusal,
    investigate_single,
    policy_context_from_evidence,
)
from audit_copilot.demo import DemoAssetFlow
from audit_copilot.models import EvidenceReport, Investigate, ReviewPacket
from audit_copilot.retrieval import DemoRetrieval

ARGS = Investigate(cycle_id="demo-cycle", item_id="demo-item", question="custody transfer review")


async def source_bundle():
    gateway = DemoAssetFlow()
    evidence = await EvidenceAgent(gateway, None).collect(ARGS)
    context = policy_context_from_evidence(evidence)
    clauses = await DemoRetrieval().search(ARGS.question, policy_context=context)
    assert clauses
    evidence_report = await EvidenceAgent(gateway, FixtureLLM()).summarize(evidence)
    policy_agent = PolicyAgent(DemoRetrieval(), FixtureLLM())
    _, policy_report = await policy_agent.run(
        ARGS.question, policy_context=context
    )
    return evidence, clauses, evidence_report, policy_report


async def test_evidence_skill_alone_collects_only_bounded_reads_and_summarizes_quotes():
    gateway = DemoAssetFlow()
    evidence = await EvidenceAgent(gateway, None).collect(ARGS)
    assert {row.tool for row in evidence} <= {
        "get_audit_item", "get_asset", "get_allocation_history",
        "get_transfers", "get_maintenance_history", "get_activity",
    }
    assert all(len(row.record_hash) == 64 for row in evidence)
    report = await EvidenceAgent(gateway, FixtureLLM()).summarize(evidence)
    assert report.facts and all(f.evidence_id in {e.id for e in evidence} for f in report.facts)


async def test_policy_skill_alone_applies_scope_date_and_returns_only_active_clauses():
    clauses, report = await PolicyAgent(DemoRetrieval(), FixtureLLM()).run(
        ARGS.question,
        policy_context={"department": "finance", "jurisdiction": "IN-RJ", "audit_date": "2026-01-01"},
    )
    assert clauses and all(c.active for c in clauses)
    assert report.refs and all(r.clause_id in {c.id for c in clauses} for r in report.refs)
    with pytest.raises(RoleRefusal, match="department, jurisdiction, and audit date"):
        await PolicyAgent(DemoRetrieval(), FixtureLLM()).run(ARGS.question)


async def test_discrepancy_analysis_role_alone_labels_and_validates_references():
    evidence, clauses, evidence_report, policy_report = await source_bundle()
    role = DiscrepancyAnalyst(FixtureLLM())
    analysis = await role.run(evidence_report, policy_report, evidence, clauses)
    assert analysis.statements
    assert {s.kind for s in analysis.statements} == {"fact", "inference"}
    assert not hasattr(role, "gateway") and not hasattr(role, "retrieval")
    with pytest.raises(RoleRefusal, match="requires evidence facts"):
        await role.run(EvidenceReport(facts=[], summary=""), policy_report, evidence, clauses)


async def test_adjudicator_role_alone_has_no_tools_and_checks_claim_citations():
    evidence, clauses, evidence_report, policy_report = await source_bundle()
    role = Adjudicator(FixtureLLM())
    finding = await role.run(evidence_report, policy_report, evidence, clauses)
    assert finding.claims and finding.claims[0].support_status == "citation_verified"
    assert not hasattr(role, "gateway") and not hasattr(role, "retrieval")


async def test_review_packet_role_alone_cannot_write_and_lists_unresolved_questions():
    evidence, clauses, evidence_report, policy_report = await source_bundle()
    analysis = await DiscrepancyAnalyst(FixtureLLM()).run(
        evidence_report, policy_report, evidence, clauses
    )
    finding = await Adjudicator(FixtureLLM()).run(
        evidence_report, policy_report, evidence, clauses
    )
    role = ReviewPacketAgent(FixtureLLM())
    questions = ["Confirm physical presence and identity."]
    packet = await role.run(evidence, finding, analysis, questions)
    assert packet.unresolved_questions == questions
    assert set(packet.evidence_ids) <= {e.id for e in evidence}
    assert not hasattr(role, "gateway") and not hasattr(role, "apply")
    with pytest.raises(RoleRefusal, match="requires evidence"):
        await role.run([], finding, analysis, questions)


async def test_single_agent_role_remains_one_model_generation_by_default():
    class CountingFixture(FixtureLLM):
        def __init__(self):
            self.calls = 0

        async def generate(self, *args):
            self.calls += 1
            return await super().generate(*args)

    llm = CountingFixture()
    result = await investigate_single(ARGS, DemoAssetFlow(), DemoRetrieval(), llm)
    assert result["finding"]["refused"] is False
    assert llm.calls == 1


async def test_review_packet_rejects_unknown_source_ids():
    class InventedPacket:
        async def generate(self, role, payload, schema):
            return ReviewPacket(
                summary="invented",
                key_findings=[],
                unresolved_questions=[],
                evidence_ids=["E404"],
                clause_ids=[],
            )

    evidence, clauses, evidence_report, policy_report = await source_bundle()
    analysis = await DiscrepancyAnalyst(FixtureLLM()).run(
        evidence_report, policy_report, evidence, clauses
    )
    finding = await Adjudicator(FixtureLLM()).run(
        evidence_report, policy_report, evidence, clauses
    )
    with pytest.raises(ValueError, match="unknown evidence"):
        await ReviewPacketAgent(InventedPacket()).run(evidence, finding, analysis, [])
