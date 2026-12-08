from datetime import datetime
from typing import Any, List
from pydantic import BaseModel, Field

from backend.app.schemas.expense import ExpenseRead


class ApproveRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)
    # Required when the receipt failed a compliance check (REQ-203 approver override)
    override_reason: str | None = Field(default=None, max_length=255)


class ReviewCommentRequest(BaseModel):
    comment: str = Field(..., min_length=3, max_length=1000)


class BatchApproveRequest(BaseModel):
    expense_ids: List[int] = Field(..., min_length=1, max_length=200)
    comment: str | None = Field(default=None, max_length=1000)


class BatchItemResult(BaseModel):
    expense_id: int
    ok: bool
    detail: str


class BatchApproveResponse(BaseModel):
    approved: int
    skipped: int
    results: List[BatchItemResult]


class ApprovalQueueResponse(BaseModel):
    status: str
    items: List[ExpenseRead]
    counts: dict


class ActivityLogRead(BaseModel):
    id: int
    timestamp: datetime
    user_id: int | None
    username: str | None
    full_name: str | None
    action_type: str
    entity_name: str
    entity_id: int | None
    details: Any
    ip_address: str | None


class ActivityLogPage(BaseModel):
    items: List[ActivityLogRead]
    total: int
    action_types: List[str]
