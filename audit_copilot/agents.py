"""Capability-separated investigation pipeline with deterministic pre-model gates."""

import asyncio
import json
from collections import defaultdict

from .assetflow import digest, project
from .models import (
    Citation,
    Claim,
    Evidence,
    EvidenceReport,
    Fact,
    Finding,
    PolicyRef,
    PolicyReport,
)


REQUIRED_EVIDENCE_FIELDS = {
    "result", "status", "condition", "assetTag", "updatedAt", "auditedAt",
    "allocatedAt", "returnedAt", "requestedAt", "completedAt", "action",
}
CONFLICT_FIELDS = {"result", "status", "condition", "assetId", "locationCode"}


def _source_text(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _has_material_evidence(evidence):
    def visit(value):
        if isinstance(value, dict):
            return any(
                (key in REQUIRED_EVIDENCE_FIELDS and item not in (None, "", [], {}))
                or visit(item)
                for key, item in value.items()
            )
        if isinstance(value, list):
            return any(visit(item) for item in value)
        return False

    return any(visit(item.data) for item in evidence)


def conflicting_facts(evidence):
    """Return deterministic conflicts where the same record ID disagrees."""
    observed = defaultdict(set)

    def visit(value):
        if isinstance(value, dict):
            record_id = value.get("id") or value.get("entityId")
            if record_id is not None:
                for key in CONFLICT_FIELDS:
                    scalar = value.get(key)
                    if isinstance(scalar, (str, int, float, bool)):
                        observed[(str(record_id), key)].add(str(scalar))
            for item in value.values():
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    for item in evidence:
        visit(item.data)
    return [
        {"record_id": record_id, "field": field, "values": sorted(values)}
        for (record_id, field), values in sorted(observed.items())
        if len(values) > 1
    ]


class EvidenceAgent:
    """Has bounded read-only MCP access, no policy retriever."""

    def __init__(self, gateway, llm):
        self.gateway, self.llm = gateway, llm

    async def collect(self, args):
        evidence = []

        async def read(tool):
            raw = await self.gateway.tool(tool, args)
            data = project(raw, tool)
            row = Evidence(
                id=f"E{len(evidence) + 1}",
                tool=tool,
                data=data,
                record_hash=digest(data),
            )
            evidence.append(row)
            return data

        await read("get_audit_item")
        asset = await read("get_asset")
        await read("get_allocation_history")
        if asset.get("status") == "ALLOCATED":
            await read("get_transfers")
        if asset.get("status") == "UNDER_MAINTENANCE" or asset.get("condition") == "DAMAGED":
            await read("get_maintenance_history")
        await read("get_activity")
        return evidence

    async def summarize(self, evidence):
        report = await self.llm.generate(
            "Evidence agent: extract only verbatim facts from the allow-listed records",
            [e.model_dump() for e in evidence],
            EvidenceReport,
        )
        byid = {e.id: _source_text(e.data) for e in evidence}
        for fact in report.facts:
            if fact.evidence_id not in byid or fact.quote not in byid[fact.evidence_id]:
                raise ValueError("Evidence quote is not in fetched record")
        return report

    async def run(self, args):
        evidence = await self.collect(args)
        report = await self.summarize(evidence)
        return evidence, report


class PolicyAgent:
    """Has retrieval, no AssetFlow/MCP gateway."""

    def __init__(self, retrieval, llm):
        self.retrieval, self.llm = retrieval, llm

    async def retrieve(self, query, threshold):
        hits = await self.retrieval.search(query)
        return [c for c in hits if c.active and c.relevance >= threshold], hits

    async def summarize(self, clauses):
        report = await self.llm.generate(
            "Policy agent: select governing clauses; do not infer asset facts",
            [c.model_dump() for c in clauses],
            PolicyReport,
        )
        byid = {c.id: c for c in clauses}
        for ref in report.refs:
            if ref.clause_id not in byid or ref.quote not in byid[ref.clause_id].text:
                raise ValueError("Policy quote is not in retrieved clause")
        return report

    async def run(self, query, threshold=0.0):
        clauses, _ = await self.retrieve(query, threshold)
        report = await self.summarize(clauses)
        return clauses, report


class Adjudicator:
    """No tools and no retrieval; accepts structured reports only."""

    def __init__(self, llm):
        self.llm = llm

    async def run(self, evidence, policy, evidence_sources, clauses):
        finding = await self.llm.generate(
            "Adjudicator: propose a finding with per-claim evidence and policy citations, or refuse. Never apply it.",
            {
                "evidence_report": evidence.model_dump(),
                "policy_report": policy.model_dump(),
            },
            Finding,
        )
        known_e = {x.evidence_id for x in evidence.facts}
        known_p = {(x.clause_id, x.quote) for x in policy.refs}
        if not set(finding.evidence_ids) <= known_e:
            raise ValueError("Unfetched evidence citation")
        if any((r.clause_id, r.quote) not in known_p for r in finding.policy_refs):
            raise ValueError("Unretrieved policy citation")
        return verify_claims(finding, evidence_sources, clauses)


def verify_claims(finding, evidence_sources, clauses):
    evidence_by_id = {x.id: _source_text(x.data) for x in evidence_sources}
    clause_by_id = {x.id: x.text for x in clauses}
    checked = []
    for claim in finding.claims:
        reasons = []
        for citation in claim.citations:
            source = (
                evidence_by_id.get(citation.source_id)
                if citation.source_type == "evidence"
                else clause_by_id.get(citation.source_id)
            )
            if source is None:
                reasons.append(f"unknown_{citation.source_type}_id")
            elif citation.quote not in source:
                reasons.append("quote_not_verbatim")
        status = "citation_verified" if claim.citations and not reasons else "unsupported"
        checked.append(
            claim.model_copy(update={"support_status": status, "support_reasons": reasons})
        )
    if not checked and not finding.refused:
        raise ValueError("Non-refused finding requires claim-level citations")
    return finding.model_copy(update={"claims": checked})


def _refusal(reason, evidence, clauses, conflicts=None):
    finding = Finding(
        category="insufficient_evidence",
        result=None,
        cause={
            "empty_evidence": "No material audit evidence was available.",
            "low_relevance": "No policy clause met the configured relevance threshold.",
            "conflicting_evidence": "The collected records contain conflicting values for the same record.",
        }[reason],
        evidence_ids=[],
        policy_refs=[],
        claims=[],
        confidence=0,
        recommended_action="Resolve the evidence gap or conflict, then run the investigation again.",
        refused=True,
        refusal_reason=reason,
    )
    return {
        "states": ["CREATED", "COLLECTING", "REFUSED"],
        "finding": finding.model_dump(),
        "evidence": [e.model_dump() for e in evidence],
        "clauses": [c.model_dump() for c in clauses],
        "evidence_report": EvidenceReport(facts=[], summary="Not generated: pre-model refusal.").model_dump(),
        "policy_report": PolicyReport(refs=[], summary="Not generated: pre-model refusal.").model_dump(),
        "conflicts": conflicts or [],
    }


async def _preflight(args, gateway, retrieval, relevance_threshold):
    evidence, raw_clauses = await asyncio.gather(
        EvidenceAgent(gateway, None).collect(args),
        retrieval.search(args.question),
    )
    clauses = [c for c in raw_clauses if c.active and c.relevance >= relevance_threshold]
    if not _has_material_evidence(evidence):
        return evidence, raw_clauses, clauses, _refusal("empty_evidence", evidence, clauses)
    if not clauses:
        return evidence, raw_clauses, clauses, _refusal("low_relevance", evidence, raw_clauses)
    conflicts = conflicting_facts(evidence)
    if conflicts:
        return evidence, raw_clauses, clauses, _refusal(
            "conflicting_evidence", evidence, clauses, conflicts
        )
    return evidence, raw_clauses, clauses, None


async def investigate(args, gateway, retrieval, llm, seconds=90, relevance_threshold=0.45):
    async with asyncio.timeout(seconds):
        evidence, raw_clauses, clauses, refused = await _preflight(
            args, gateway, retrieval, relevance_threshold
        )
        if refused:
            return refused
        (er, pr) = await asyncio.gather(
            EvidenceAgent(gateway, llm).summarize(evidence),
            PolicyAgent(retrieval, llm).summarize(clauses),
        )
        finding = await Adjudicator(llm).run(er, pr, evidence, clauses)
        return {
            "states": ["CREATED", "COLLECTING", "ADJUDICATING", "REFUSED" if finding.refused else "AWAITING_REVIEW"],
            "finding": finding.model_dump(),
            "evidence": [e.model_dump() for e in evidence],
            "clauses": [c.model_dump() for c in clauses],
            "evidence_report": er.model_dump(),
            "policy_report": pr.model_dump(),
            "conflicts": [],
        }


async def investigate_single(args, gateway, retrieval, llm, seconds=90, relevance_threshold=0.45):
    """One-generation baseline with exactly the same deterministic preflight."""
    async with asyncio.timeout(seconds):
        evidence, raw_clauses, clauses, refused = await _preflight(
            args, gateway, retrieval, relevance_threshold
        )
        if refused:
            return refused
        evidence_report = EvidenceReport(
            facts=[
                Fact(evidence_id=e.id, quote=_source_text(e.data)[:1800])
                for e in evidence if e.data
            ],
            summary="Mechanical allow-listed record projection; no separate agent call.",
        )
        policy_report = PolicyReport(
            refs=[PolicyRef(clause_id=c.id, quote=c.text) for c in clauses],
            summary="Retrieved clauses supplied directly to the single-agent baseline.",
        )
        finding = await llm.generate(
            "Single-agent baseline: inspect only these allow-listed records and active clauses. Return claim-level citations or refuse.",
            {
                "records": [e.model_dump() for e in evidence],
                "clauses": [c.model_dump() for c in clauses],
                "evidence_report": evidence_report.model_dump(),
                "policy_report": policy_report.model_dump(),
            },
            Finding,
        )
        if not set(finding.evidence_ids) <= {e.id for e in evidence}:
            raise ValueError("Unfetched evidence citation")
        clause_by_id = {c.id: c for c in clauses}
        if any(r.clause_id not in clause_by_id or r.quote not in clause_by_id[r.clause_id].text for r in finding.policy_refs):
            raise ValueError("Unretrieved policy citation")
        finding = verify_claims(finding, evidence, clauses)
        return {
            "states": ["CREATED", "COLLECTING", "ADJUDICATING", "REFUSED" if finding.refused else "AWAITING_REVIEW"],
            "finding": finding.model_dump(),
            "evidence": [e.model_dump() for e in evidence],
            "clauses": [c.model_dump() for c in clauses],
            "evidence_report": evidence_report.model_dump(),
            "policy_report": policy_report.model_dump(),
            "conflicts": [],
        }


class FixtureLLM:
    """Deterministic plumbing fixture only; not an accuracy or refusal model."""

    async def generate(self, role, payload, schema):
        if schema is EvidenceReport:
            return EvidenceReport(
                facts=[
                    Fact(evidence_id=e["id"], quote=_source_text(e["data"])[:1800])
                    for e in payload
                    if e["data"]
                ],
                summary="Synthetic, allow-listed record excerpts; human investigation required.",
            )
        if schema is PolicyReport:
            return PolicyReport(
                refs=[PolicyRef(clause_id=c["id"], quote=c["text"]) for c in payload[:2]],
                summary="Authored demonstration policies, not organizational authority.",
            )
        er, pr = payload["evidence_report"], payload["policy_report"]
        if not pr["refs"] or not er["facts"]:
            return Finding(
                category="insufficient_evidence",
                result=None,
                cause="No grounded context.",
                evidence_ids=[],
                policy_refs=[],
                claims=[],
                confidence=0,
                recommended_action="Ask a human auditor.",
                refused=True,
                refusal_reason="low_relevance",
            )
        first_fact = er["facts"][0]
        first_policy = pr["refs"][0]
        claim = Claim(
            text="The audit record and policy require a human custody review.",
            citations=[
                Citation(source_type="evidence", source_id=first_fact["evidence_id"], quote=first_fact["quote"]),
                Citation(source_type="policy", source_id=first_policy["clause_id"], quote=first_policy["quote"]),
            ],
        )
        return Finding(
            category="transferred",
            result="MISSING",
            cause="SYNTHETIC DEMO: transfer history warrants human investigation; preserve the existing observation.",
            evidence_ids=[f["evidence_id"] for f in er["facts"]],
            policy_refs=[PolicyRef(**r) for r in pr["refs"]],
            claims=[claim],
            confidence=0.5,
            recommended_action="Contact the receiving custodian; do not infer physical presence from a transfer.",
            refused=False,
        )
