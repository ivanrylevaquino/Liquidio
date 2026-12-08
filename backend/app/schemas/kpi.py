from datetime import datetime
from decimal import Decimal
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


class ReportTiming(BaseModel):
    report_id: int
    report_number: str
    minutes: float


class OcrFieldStat(BaseModel):
    """How often staff kept an OCR value as read, per receipt field (in-use estimate, not the K13 benchmark)."""
    field: str
    label: str
    receipts: int
    corrected: int
    missed: int
    kept_pct: float | None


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
    k1_reports: List[ReportTiming] = Field(default_factory=list)
    ocr_receipts_confirmed: int = 0
    ocr_fields: List[OcrFieldStat] = Field(default_factory=list)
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
    # Points each statement adds to the score (0-4, higher is better for every item)
    item_contributions: List[float | None] = Field(default_factory=list)
    scores: List[float] = Field(default_factory=list)
    band: str | None = None


class BaselineRow(BaseModel):
    key: str
    label: str
    kind: Literal["phase", "kpi"]
    as_is_minutes: Decimal | None = None
    to_be_minutes: Decimal | None = None
    note: str | None = None


class BaselinesResponse(BaseModel):
    rows: List[BaselineRow]
    updated_at: datetime | None = None
    updated_by: str | None = None


class BaselineIn(BaseModel):
    key: str = Field(..., max_length=50)
    as_is_minutes: Decimal | None = Field(default=None, ge=0, le=100000)
    to_be_minutes: Decimal | None = Field(default=None, ge=0, le=100000)
    note: str | None = Field(default=None, max_length=255)


class BaselinesUpdate(BaseModel):
    rows: List[BaselineIn] = Field(..., min_length=1, max_length=20)
