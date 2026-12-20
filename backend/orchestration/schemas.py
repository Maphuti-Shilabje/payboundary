from enum import StrEnum
from typing import Any, TypedDict

from pydantic import BaseModel, Field


class TriageCategory(StrEnum):
    PAYROLL_DISPUTE = "PAYROLL_DISPUTE"
    CCMA_LEGAL = "CCMA_LEGAL"
    MEDICAL_DIAGNOSIS = "MEDICAL_DIAGNOSIS"
    BARGAINING_COUNCIL = "BARGAINING_COUNCIL"


class DisputeExtraction(BaseModel):
    category: TriageCategory = TriageCategory.PAYROLL_DISPUTE
    employee_id: str | None = None
    incident_date: str | None = None
    pay_period: str | None = None
    claimed_weekday_ot_hours: str = "0"
    claimed_max_weekly_ot_hours: str = "0"
    claimed_unscheduled_sunday_hours: str = "0"
    claimed_rostered_sunday_hours: str = "0"
    claimed_public_holiday_hours: str = "0"
    missing_slots: list[str] = Field(default_factory=list)
    clarification_question: str | None = None
    evidence_spans: list[str] = Field(default_factory=list)
    provenance: str = "untrusted_external"
    taint_flags: list[str] = Field(default_factory=list)
    confidence: float = 0.9

    @property
    def requires_clarification(self) -> bool:
        return self.category == TriageCategory.PAYROLL_DISPUTE and bool(self.missing_slots)


class DisputeGraphState(TypedDict, total=False):
    run_id: str
    tenant_id: str
    redacted_text: str
    attachment_text: str
    provenance: str
    extraction: dict[str, Any]
    status: str
    reply: str
    escalation_category: str | None
    engine_calc_id: str | None
    payslip_id: str | None
    erp_record_version: int | None
    adjustment_delta: str | None
    diff_payload: dict[str, Any]
    citations: list[dict[str, Any]]
    requires_hitl: bool
    force_hitl: bool
    approval_checkpoint_id: str | None
    hitl_decision: dict[str, Any] | None
    denial_code: str | None
    stale_conflict: bool
    idempotency_key: str
