from audit_copilot.agents import Adjudicator
from audit_copilot.models import (
    Citation,
    Claim,
    Clause,
    Evidence,
    EvidenceReport,
    Fact,
    Finding,
    PolicyRef,
    PolicyReport,
)


def _sources():
    evidence = [
        Evidence(
            id="E1",
            tool="get_asset",
            data={"status": "ALLOCATED"},
            record_hash="a" * 64,
        )
    ]
    clauses = [
        Clause(
            id="P1",
            title="Custody",
            text="A transfer is not proof of physical presence.",
            source="synthetic-policy",
        )
    ]
    return evidence, clauses


async def test_claim_quote_verified_verbatim_or_marked_unsupported():
    evidence_sources, clauses = _sources()
    evidence = EvidenceReport(facts=[Fact(evidence_id="E1", quote="ALLOCATED")], summary="facts")
    policy = PolicyReport(
        refs=[PolicyRef(clause_id="P1", quote=clauses[0].text)], summary="policy"
    )

    class Model:
        async def generate(self, *args):
            return Finding(
                category="transferred",
                result="MISSING",
                cause="Review custody",
                evidence_ids=["E1"],
                policy_refs=policy.refs,
                claims=[
                    Claim(
                        text="A transfer proves physical presence.",
                        citations=[Citation(source_type="policy", source_id="P1", quote="A transfer is proof")],
                    ),
                    Claim(
                        text="The asset status is allocated.",
                        citations=[Citation(source_type="evidence", source_id="E1", quote='"status":"ALLOCATED"')],
                    ),
                ],
                confidence=0.5,
                recommended_action="Review manually",
            )

    result = await Adjudicator(Model()).run(evidence, policy, evidence_sources, clauses)
    assert result.claims[0].support_status == "unsupported"
    assert "quote_not_verbatim" in result.claims[0].support_reasons
    assert result.claims[1].support_status == "citation_verified"


async def test_claim_without_any_citation_is_unsupported():
    evidence_sources, clauses = _sources()
    claim = Claim(text="A claim with no citation", citations=[])
    finding = Finding(
        category="transferred",
        result="MISSING",
        cause="Review custody",
        evidence_ids=["E1"],
        policy_refs=[PolicyRef(clause_id="P1", quote=clauses[0].text)],
        claims=[claim],
        confidence=0.5,
        recommended_action="Review manually",
    )
    from audit_copilot.agents import verify_claims

    checked = verify_claims(finding, evidence_sources, clauses)
    assert checked.claims[0].support_status == "unsupported"
    assert checked.claims[0].support_reasons == []
