import json
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


SENSITIVE_TEXT = re.compile(
    r"(?i)(?:[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}|\bBearer\s+\S+|"
    r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{12,}|"
    r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{8,}\b|"
    r"(?:password|api[_-]?key|access[_-]?token)\s*[:=]\s*\S+)"
)


def contains_sensitive_text(value: str) -> bool:
    return bool(SENSITIVE_TEXT.search(value))


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def reject_sensitive_literals(self):
        def walk(value):
            if isinstance(value, str):
                if contains_sensitive_text(value):
                    raise ValueError("Sensitive literal rejected by data-minimization guard")
            elif isinstance(value, dict):
                for key, child in value.items():
                    walk(key)
                    walk(child)
            elif isinstance(value, (list, tuple)):
                for child in value:
                    walk(child)

        walk(self.model_dump(mode="python"))
        return self


class Investigate(Strict):
    cycle_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
    item_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
    question: str = Field(
        default="Investigate the recorded audit result against asset custody and policy.",
        max_length=2000,
    )

    @field_validator("question")
    @classmethod
    def question_has_no_sensitive_literals(cls, value):
        if contains_sensitive_text(value):
            raise ValueError("Remove emails, tokens, and secret literals from the question")
        return value


class Clause(Strict):
    id: str
    title: str
    text: str
    source: str
    version: str = "demo-v1"
    relevance: float = Field(default=1.0, ge=0, le=1)
    active: bool = True
    department: str | None = None
    jurisdiction: str | None = None
    effective_from: str | None = None
    effective_to: str | None = None

    @model_validator(mode="after")
    def valid_effective_dates(self):
        start = date.fromisoformat(self.effective_from) if self.effective_from else None
        end = date.fromisoformat(self.effective_to) if self.effective_to else None
        if start and end and end < start:
            raise ValueError("effective_to must not precede effective_from")
        return self

    @field_validator("title", "text", "source")
    @classmethod
    def policy_text_has_no_sensitive_literals(cls, value):
        if contains_sensitive_text(value):
            raise ValueError("Policy content contains a sensitive literal")
        return value


class Evidence(Strict):
    id: str
    tool: str
    data: dict
    record_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("data")
    @classmethod
    def evidence_has_no_sensitive_literals(cls, value):
        if contains_sensitive_text(json.dumps(value, sort_keys=True)):
            raise ValueError("Evidence contains a sensitive literal after projection")
        return value


class AnalysisStatement(Strict):
    statement: str = Field(min_length=1, max_length=2000)
    kind: Literal["fact", "inference"]
    evidence_ids: list[str] = Field(min_length=1, max_length=24)
    clause_ids: list[str] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def inference_has_policy_context(self):
        if self.kind == "inference" and not self.clause_ids:
            raise ValueError("Inferences require at least one policy clause ID")
        return self


class DiscrepancyAnalysis(Strict):
    statements: list[AnalysisStatement] = Field(max_length=48)


class ReviewPacket(Strict):
    summary: str = Field(min_length=1, max_length=4000)
    key_findings: list[str] = Field(max_length=12)
    unresolved_questions: list[str] = Field(max_length=16)
    evidence_ids: list[str] = Field(max_length=24)
    clause_ids: list[str] = Field(max_length=8)


class Citation(Strict):
    source_type: Literal["evidence", "policy"]
    source_id: str
    quote: str = Field(min_length=1, max_length=2000)


class Claim(Strict):
    text: str = Field(min_length=1, max_length=2000)
    citations: list[Citation] = Field(max_length=8)
    support_status: Literal["citation_verified", "unsupported"] = "unsupported"
    support_reasons: list[str] = Field(default_factory=list, max_length=8)


class Fact(Strict):
    evidence_id: str
    quote: str = Field(min_length=1, max_length=2000)


class EvidenceReport(Strict):
    facts: list[Fact] = Field(max_length=24)
    summary: str = Field(max_length=4000)


class PolicyRef(Strict):
    clause_id: str
    quote: str = Field(min_length=1, max_length=2000)


class PolicyReport(Strict):
    refs: list[PolicyRef] = Field(max_length=8)
    summary: str = Field(max_length=4000)


class Finding(Strict):
    category: Literal[
        "clean",
        "transferred",
        "maintenance",
        "disposed",
        "missing",
        "damaged",
        "duplicate_tag",
        "insufficient_evidence",
    ]
    result: Literal["VERIFIED", "MISSING", "DAMAGED"] | None
    cause: str = Field(max_length=3000)
    evidence_ids: list[str] = Field(max_length=24)
    policy_refs: list[PolicyRef] = Field(max_length=8)
    claims: list[Claim] = Field(default_factory=list, max_length=24)
    confidence: float = Field(ge=0, le=1)
    recommended_action: str = Field(max_length=2000)
    refused: bool = False
    refusal_reason: Literal["empty_evidence", "low_relevance", "conflicting_evidence", "missing_policy_context", "model_insufficient"] | None = None

    @model_validator(mode="after")
    def grounded(self):
        if self.refused:
            if self.result is not None or self.category != "insufficient_evidence":
                raise ValueError("Refusals cannot propose an audit mark")
            if self.refusal_reason is None:
                raise ValueError("Refusals require a structured refusal reason")
        elif (
            not self.evidence_ids
            or not self.policy_refs
            or not self.claims
            or self.result is None
            or self.category == "insufficient_evidence"
        ):
            raise ValueError(
                "Non-refused findings require evidence, policy and a result"
            )
        if not self.refused:
            expected = {
                "clean": "VERIFIED",
                "missing": "MISSING",
                "damaged": "DAMAGED",
            }.get(self.category)
            if expected and self.result != expected:
                raise ValueError("Finding category conflicts with proposed result")
        return self


class Review(Strict):
    action: Literal["approve", "reject"]
    note: str = Field(min_length=1, max_length=2000)

    @field_validator("note")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("A nonblank human review note is required")
        return value


class ToolArgs(Strict):
    cycle_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
    item_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
