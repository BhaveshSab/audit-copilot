import logging

import pytest

from audit_copilot.models import Clause
from audit_copilot.retrieval import DemoRetrieval, filter_applicable_clauses


CONTEXT = {
    "department": "finance",
    "jurisdiction": "IN-RJ",
    "audit_date": "2026-06-01",
}


def clause(clause_id, **overrides):
    values = {
        "id": clause_id,
        "title": "Custody transfer policy",
        "text": "Review custody and transfer records before resolving discrepancies.",
        "source": "synthetic-test-policy",
        "version": "test-v1",
        "active": True,
        "department": "finance",
        "jurisdiction": "IN-RJ",
        "effective_from": "2020-01-01",
        "effective_to": None,
    }
    values.update(overrides)
    return Clause(**values)


async def test_expired_future_and_wrong_department_clauses_are_filtered_before_return():
    retriever = DemoRetrieval([
        clause("eligible"),
        clause("expired", effective_to="2025-12-31"),
        clause("future", effective_from="2027-01-01"),
        clause("wrong-department", department="legal"),
        clause("wrong-jurisdiction", jurisdiction="IN-KA"),
    ])
    hits, diagnostics = await retriever.search_with_diagnostics(
        "custody transfer records", policy_context=CONTEXT
    )
    assert {hit.id for hit in hits} == {"eligible"}
    reasons = {row["clause_id"]: row["reason"] for row in diagnostics["excluded"]}
    assert reasons == {
        "expired": "expired",
        "future": "not_yet_effective",
        "wrong-department": "department_mismatch",
        "wrong-jurisdiction": "jurisdiction_mismatch",
    }


async def test_missing_clause_metadata_is_excluded_and_logged(caplog):
    missing = Clause(
        id="missing-metadata",
        title="Custody policy",
        text="Review custody records.",
        source="synthetic-test-policy",
    )
    retriever = DemoRetrieval([clause("eligible"), missing])
    with caplog.at_level(logging.WARNING, logger="audit_copilot.retrieval"):
        hits, diagnostics = await retriever.search_with_diagnostics(
            "custody records", policy_context=CONTEXT
        )
    assert {hit.id for hit in hits} == {"eligible"}
    assert diagnostics["excluded"] == [{
        "clause_id": "missing-metadata",
        "reason": "missing_clause_metadata",
        "fields": ["department", "effective_from", "effective_to", "jurisdiction"],
    }]
    assert "clause_id=missing-metadata reason=missing_clause_metadata" in caplog.text


@pytest.mark.parametrize("missing", ["department", "jurisdiction", "audit_date"])
async def test_missing_audit_context_fails_closed_and_logs_reason(missing, caplog):
    context = {**CONTEXT}
    context.pop(missing)
    retriever = DemoRetrieval([clause("eligible")])
    with caplog.at_level(logging.WARNING, logger="audit_copilot.retrieval"):
        hits, diagnostics = await retriever.search_with_diagnostics(
            "custody records", policy_context=context
        )
    assert hits == []
    assert diagnostics["reason"] == "missing_audit_context"
    assert diagnostics["missing_context_fields"] == [missing]
    assert f"field={missing}" in caplog.text


def test_open_ended_effective_to_must_be_explicit_metadata():
    missing_end_date_key = Clause(
        id="no-effective-to-key",
        title="Custody policy",
        text="Review custody records.",
        source="synthetic-test-policy",
        department="finance",
        jurisdiction="IN-RJ",
        effective_from="2020-01-01",
    )
    eligible, diagnostics = filter_applicable_clauses([missing_end_date_key], CONTEXT)
    assert not eligible
    assert diagnostics["excluded"][0]["reason"] == "missing_clause_metadata"
