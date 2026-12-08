from datetime import date, datetime
from decimal import Decimal
from typing import List
from pydantic import BaseModel, Field


class EligibleExpense(BaseModel):
    expense_id: int
    expense_date: date
    vendor_name: str
    or_number: str | None
    description: str | None
    line_items: str
    dost_amount: Decimal
    citu_amount: Decimal
    non_reimbursable_amount: Decimal
    drive_url: str | None
    receipt_ids: List[int]
    is_valid_receipt: bool
    invalid_override_reason: str | None
    compliant: bool
    problems: List[str] = Field(default_factory=list)


class EligibleExpensesResponse(BaseModel):
    project_id: int
    period_start: date
    period_end: date
    items: List[EligibleExpense]


class ReportGenerateRequest(BaseModel):
    period_start: date
    period_end: date
    expense_ids: List[int] = Field(..., min_length=1, max_length=1000)
    report_started_at: datetime | None = None


class ReportItemRead(BaseModel):
    seq: int
    expense_id: int
    expense_date: date
    or_number: str | None
    payee: str
    particulars: str
    line_item_code: str | None
    line_item_name: str | None
    amount: Decimal
    cumulative: Decimal
    drive_url: str | None
    receipt_id: int | None


class LineItemReportRow(BaseModel):
    line_item_id: int | None
    item_code: str | None
    category_name: str | None
    approved_dost: Decimal
    prior_dost: Decimal
    this_report: Decimal
    cumulative: Decimal
    balance: Decimal


class ReportTotals(BaseModel):
    dost_this_report: Decimal
    prior_cumulative_dost: Decimal
    cumulative_dost: Decimal
    approved_dost_budget: Decimal
    balance_dost: Decimal
    citu_this_report: Decimal
    item_count: int
    annex_count: int


class ReportSummary(BaseModel):
    id: int
    project_id: int
    report_number: str
    period_start: date
    period_end: date
    total_disbursed_dost: Decimal
    total_citu_counterpart: Decimal
    generated_by: str | None
    generated_at: datetime


class ReportDetail(BaseModel):
    summary: ReportSummary
    project_code: str
    project_title: str
    funding_agency: str
    implementing_agency: str
    project_start: date
    project_end: date
    dost_items: List[ReportItemRead]
    citu_items: List[ReportItemRead]
    line_items: List[LineItemReportRow]
    totals: ReportTotals
    warnings: List[str] = Field(default_factory=list)
    period_label: str = ""   # e.g. "1 February – 30 June 2026"
    summary_text: str = ""   # plain-language summary built from the report's own figures
