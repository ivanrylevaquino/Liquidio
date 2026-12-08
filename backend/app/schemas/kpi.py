from datetime import datetime
from typing import List, Literal
from pydantic import BaseModel, Field


class KpiEventRequest(BaseModel):
    event_type: Literal["ENCODING_STARTED", "REPORT_STARTED"]
    project_id: int | None = None


class KpiEventResponse(BaseModel):
    event_type: str
    started_at: datetime


class DurationStats(BaseModel):
    count: int
    mean: float | None
    median: float | None
    max: float | None


class KpiSummary(BaseModel):
    project_id: int | None
    k1_report_minutes: DurationStats
    k1_target_minutes: int = 60
    k1_within_target: int
    k2_encoding_seconds: DurationStats
    k2_encoding_seconds_ocr: DurationStats
    k2_encoding_seconds_manual: DurationStats
    k5_evidence_linkage_pct: float | None
    k8_funding_coverage_pct: float | None
    k9_classification_agreement_pct: float | None
    k9_rule_matched_expenses: int
    k10_ocr_field_corrections: int
    k10_expense_edits: int
    k10_expenses_returned: int
    k15_sus_mean: float | None
    k15_sus_responses: int
    receipts_scanned: int
    expenses_total: int
    notes: List[str] = Field(default_factory=list)


class SusSubmit(BaseModel):
    answers: List[int] = Field(..., min_length=10, max_length=10)
    comment: str | None = Field(default=None, max_length=2000)


class SusResult(BaseModel):
    id: int
    score: float


class SusSummary(BaseModel):
    responses: int
    mean: float | None
    median: float | None
    min: float | None
    max: float | None
    target: float = 70.0
    meets_target: bool | None
    item_means: List[float | None]
