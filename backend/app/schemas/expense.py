from datetime import date, datetime
from decimal import Decimal
from typing import List, Literal
from pydantic import BaseModel, ConfigDict, Field

FundingSourceType = Literal["DOST_REIMBURSABLE", "CITU_COUNTERPART"]
# REQ-303: NON_REIMBURSABLE is the personal portion of a receipt; it is kept on
# record but never charged to a budget or included in a claim.
SplitFundingSource = Literal["DOST_REIMBURSABLE", "CITU_COUNTERPART", "NON_REIMBURSABLE"]
PayorType = Literal["INSTITUTION", "BLANK", "PERSONAL"]
ExpenseStatus = Literal["PENDING_REVIEW", "APPROVED", "RETURNED", "REJECTED", "LIQUIDATED"]


class ManualExpenseCreate(BaseModel):
    """Request payload for UC-1.2 Manual Expense Entry (single 100% funding allocation)."""
    project_id: int
    line_item_id: int
    funding_source: FundingSourceType
    expense_date: date
    vendor_name: str = Field(default="", max_length=150)
    vendor_tin: str | None = Field(default=None, max_length=30)
    vendor_address: str | None = Field(default=None, max_length=255)
    payor_name: str = Field(default="", max_length=100)
    payor_type: PayorType = "INSTITUTION"
    total_amount: Decimal = Field(..., gt=Decimal("0"), description="Expense amount must be strictly positive")
    description: str | None = Field(default=None)
    or_number: str | None = Field(default=None, max_length=50)
    paper_file_ref: str | None = Field(default=None, max_length=100)
    override_reason: str | None = Field(default=None, max_length=255)


class SplitAllocationIn(BaseModel):
    """One portion of a receipt (REQ-302). Personal portions need no line item."""
    funding_source: SplitFundingSource
    line_item_id: int | None = None
    amount: Decimal = Field(..., gt=Decimal("0"))


class ExpenseFields(BaseModel):
    expense_date: date
    vendor_name: str = Field(default="", max_length=150)
    vendor_tin: str | None = Field(default=None, max_length=30)
    vendor_address: str | None = Field(default=None, max_length=255)
    payor_name: str = Field(default="", max_length=100)
    payor_type: PayorType | None = Field(default=None, description="Inferred from payor_name when omitted")
    total_amount: Decimal = Field(..., gt=Decimal("0"))
    description: str | None = None
    or_number: str | None = Field(default=None, max_length=50)
    paper_file_ref: str | None = Field(default=None, max_length=100)
    splits: List[SplitAllocationIn] = Field(..., min_length=1, max_length=20)
    override_reason: str | None = Field(default=None, max_length=255)


class ExpenseCreate(ExpenseFields):
    """
    Unified expense encoding (manual or OCR-confirmed): receipt fields, one or more
    split portions that must sum to the total, optional link to a scanned receipt,
    and the time encoding started (REQ-405, KPI K2).
    """
    project_id: int
    receipt_image_id: int | None = None
    encoding_started_at: datetime | None = None


class ExpenseUpdate(ExpenseFields):
    """Edit a PENDING_REVIEW or RETURNED expense; the old splits are replaced."""


class SplitAllocationRead(BaseModel):
    id: int
    line_item_id: int | None
    line_item_code: str | None = None
    line_item_name: str | None = None
    funding_source: str
    allocated_amount: Decimal
    is_overridden: bool
    override_reason: str | None

    model_config = ConfigDict(from_attributes=True)


class ReceiptImageRead(BaseModel):
    id: int
    expense_id: int | None
    project_id: int | None
    file_name: str
    content_type: str | None
    gdrive_file_id: str | None
    gdrive_view_url: str | None
    storage_status: str
    ocr_engine: str | None
    uploaded_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExpenseValidationResult(BaseModel):
    """Validation flags returned for a saved expense."""
    is_valid_receipt: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    checks: dict = Field(default_factory=dict)


class ExpenseRead(BaseModel):
    """Serialized Expense record."""
    id: int
    project_id: int
    encoded_by_id: int
    encoded_by_name: str | None = None
    line_item_id: int | None
    expense_date: date
    vendor_name: str
    vendor_tin: str | None
    vendor_address: str | None
    payor_name: str
    payor_type: str
    total_amount: Decimal
    description: str | None
    or_number: str | None = None
    paper_file_ref: str | None = None
    is_valid_receipt: bool
    status: str
    created_at: datetime
    updated_at: datetime | None = None
    funding_source: str | None = None
    suggested_funding_source: str | None = None
    classification_rule_id: int | None = None
    approved_by_id: int | None = None
    approved_by_name: str | None = None
    review_comment: str | None = None
    reviewed_at: datetime | None = None
    invalid_override_by_id: int | None = None
    invalid_override_reason: str | None = None
    splits: List[SplitAllocationRead] = Field(default_factory=list)
    receipts: List[ReceiptImageRead] = Field(default_factory=list)
    validation: ExpenseValidationResult | None = None

    model_config = ConfigDict(from_attributes=True)


class ManualExpenseResponse(BaseModel):
    """Response returned after saving an expense with validation flags."""
    expense: ExpenseRead
    validation: ExpenseValidationResult
    notices: List[str] = Field(default_factory=list)


class ProjectExpensesListResponse(BaseModel):
    """Project-scoped list of recorded expenses."""
    project_id: int
    items: List[ExpenseRead]
    total_count: int
