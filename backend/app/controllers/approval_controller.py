import json
from datetime import datetime
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import require_roles, client_ip_of, ROLE_ADMIN, ROLE_APPROVER
from backend.app.models.user import User
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.schemas.approval import (
    ActivityLogPage,
    ActivityLogRead,
    ApprovalQueueResponse,
    ApproveRequest,
    BatchApproveRequest,
    BatchApproveResponse,
    ReviewCommentRequest,
)
from backend.app.schemas.expense import ExpenseRead
from backend.app.services.approval_service import ApprovalService

router = APIRouter(tags=["Approvals & Activity Log"])
reviewers = require_roles(ROLE_APPROVER)
log_viewers = require_roles(ROLE_APPROVER, ROLE_ADMIN)


@router.get("/api/approvals", response_model=ApprovalQueueResponse)
def approval_queue(
    status: str = "PENDING_REVIEW",
    project_id: int | None = None,
    current_user: User = Depends(reviewers),
    db: Session = Depends(get_db),
):
    """UC-4.3: Review queue with filter tabs (Pending, Approved, Returned, Rejected, Liquidated)."""
    return ApprovalService.queue(db, status, project_id)


@router.post("/api/expenses/{expense_id}/approve", response_model=ExpenseRead)
def approve_expense(
    expense_id: int,
    body: ApproveRequest,
    request: Request,
    current_user: User = Depends(reviewers),
    db: Session = Depends(get_db),
):
    """Approve a pending expense. Flagged receipts need override_reason (logged as RECEIPT_INVALID_OVERRIDE)."""
    return ApprovalService.approve(db, expense_id, body, current_user, client_ip_of(request))


@router.post("/api/expenses/{expense_id}/return", response_model=ExpenseRead)
def return_expense(
    expense_id: int,
    body: ReviewCommentRequest,
    request: Request,
    current_user: User = Depends(reviewers),
    db: Session = Depends(get_db),
):
    """Return a pending expense to the encoder for revision, with a required comment."""
    return ApprovalService.return_for_revision(db, expense_id, body.comment, current_user, client_ip_of(request))


@router.post("/api/expenses/{expense_id}/reject", response_model=ExpenseRead)
def reject_expense(
    expense_id: int,
    body: ReviewCommentRequest,
    request: Request,
    current_user: User = Depends(reviewers),
    db: Session = Depends(get_db),
):
    """Reject a pending expense with a required comment; its amounts are released back to the budget."""
    return ApprovalService.reject(db, expense_id, body.comment, current_user, client_ip_of(request))


@router.post("/api/approvals/batch-approve", response_model=BatchApproveResponse)
def batch_approve(
    body: BatchApproveRequest,
    request: Request,
    current_user: User = Depends(reviewers),
    db: Session = Depends(get_db),
):
    """Approve several compliant expenses at once; flagged ones are skipped and reported."""
    return ApprovalService.batch_approve(db, body.expense_ids, body.comment, current_user, client_ip_of(request))


def _to_read(log) -> ActivityLogRead:
    try:
        details = json.loads(log.details_json)
    except (TypeError, ValueError):
        details = log.details_json
    return ActivityLogRead(
        id=log.id,
        timestamp=log.timestamp,
        user_id=log.user_id,
        username=log.user.username if log.user else None,
        full_name=log.user.full_name if log.user else None,
        action_type=log.action_type,
        entity_name=log.entity_name,
        entity_id=log.entity_id,
        details=details,
        ip_address=log.ip_address,
    )


@router.get("/api/activity-logs", response_model=ActivityLogPage)
def activity_logs(
    action_type: str | None = None,
    entity_name: str | None = None,
    entity_id: int | None = None,
    user_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    q: str | None = None,
    skip: int = 0,
    limit: int = 50,
    current_user: User = Depends(log_viewers),
    db: Session = Depends(get_db),
):
    """Searchable, filterable, read-only view of the append-only activity log (UC-4.3)."""
    limit = max(1, min(limit, 500))
    items, total = ActivityLogRepository.search(
        db, action_type, entity_name, entity_id, user_id, date_from, date_to, q, skip, limit
    )
    return ActivityLogPage(
        items=[_to_read(i) for i in items],
        total=total,
        action_types=ActivityLogRepository.distinct_action_types(db),
    )


@router.get("/api/expenses/{expense_id}/history", response_model=ActivityLogPage)
def expense_history(
    expense_id: int,
    current_user: User = Depends(require_roles(ROLE_APPROVER, ROLE_ADMIN, "ENCODER")),
    db: Session = Depends(get_db),
):
    """Revision history of one expense (creation, edits, splits, overrides, reviews)."""
    items, total = ActivityLogRepository.search(db, entity_name="expenses", entity_id=expense_id, limit=200)
    return ActivityLogPage(items=[_to_read(i) for i in items], total=total, action_types=[])
