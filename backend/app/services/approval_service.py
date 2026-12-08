from datetime import datetime, timezone
from typing import List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.app.models.expense import Expense
from backend.app.models.user import User
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.repositories.expense_repository import ExpenseRepository
from backend.app.schemas.approval import (
    ApprovalQueueResponse,
    ApproveRequest,
    BatchApproveResponse,
    BatchItemResult,
)
from backend.app.schemas.expense import ExpenseRead
from backend.app.services.expense_service import ExpenseService, serialize_expense

QUEUE_STATUSES = ("PENDING_REVIEW", "APPROVED", "RETURNED", "REJECTED", "LIQUIDATED")


class ApprovalService:
    """
    UC-4.3: Project Head reviews encoded expenses and approves, returns or rejects
    them with comments. A receipt that failed a compliance check can only be
    approved with a written override (REQ-203). An approver cannot approve an
    expense they encoded themselves (separation of duties).
    """

    @staticmethod
    def queue(db: Session, status_filter: str, project_id: int | None) -> ApprovalQueueResponse:
        if status_filter not in QUEUE_STATUSES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unknown status '{status_filter}'.")
        items = ExpenseRepository.get_queue(db, status_filter, project_id)
        found = ExpenseRepository.count_by_status(db, project_id)
        counts = {s: found.get(s, 0) for s in QUEUE_STATUSES}
        return ApprovalQueueResponse(status=status_filter, items=[serialize_expense(e) for e in items], counts=counts)

    @staticmethod
    def _load_pending(db: Session, expense_id: int, acting_user: User) -> Expense:
        expense = ExpenseRepository.get_by_id(db, expense_id)
        if not expense:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Expense with ID {expense_id} not found.")
        if expense.status != "PENDING_REVIEW":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Only expenses pending review can be acted on (this one is {expense.status})."
            )
        if expense.encoded_by_id == acting_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot review an expense you encoded yourself; another approver must review it."
            )
        return expense

    @staticmethod
    def _approve(db: Session, expense: Expense, body: ApproveRequest, acting_user: User, client_ip: str | None) -> None:
        override = (body.override_reason or "").strip()
        if not expense.is_valid_receipt:
            if len(override) < 10:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="This receipt failed a compliance check; approving it requires an override justification (at least 10 characters)."
                )
            expense.invalid_override_by_id = acting_user.id
            expense.invalid_override_reason = override
            ActivityLogRepository.insert(
                db=db,
                action_type="RECEIPT_INVALID_OVERRIDE",
                entity_name="expenses",
                entity_id=expense.id,
                user_id=acting_user.id,
                details={"reason": override},
                ip_address=client_ip,
                commit=False,
            )
        expense.status = "APPROVED"
        expense.approved_by_id = acting_user.id
        expense.review_comment = (body.comment or "").strip() or None
        expense.reviewed_at = datetime.now(timezone.utc)
        ActivityLogRepository.insert(
            db=db,
            action_type="EXPENSE_APPROVED",
            entity_name="expenses",
            entity_id=expense.id,
            user_id=acting_user.id,
            details={
                "project_id": expense.project_id,
                "total_amount": str(expense.total_amount),
                "comment": expense.review_comment,
                "invalid_override": bool(not expense.is_valid_receipt),
            },
            ip_address=client_ip,
            commit=False,
        )

    @staticmethod
    def approve(db: Session, expense_id: int, body: ApproveRequest, acting_user: User, client_ip: str | None) -> ExpenseRead:
        expense = ApprovalService._load_pending(db, expense_id, acting_user)
        try:
            ApprovalService._approve(db, expense, body, acting_user, client_ip)
            db.commit()
        except Exception:
            db.rollback()
            raise
        return ExpenseService.get_expense_by_id(db, expense_id)

    @staticmethod
    def return_for_revision(db: Session, expense_id: int, comment: str, acting_user: User, client_ip: str | None) -> ExpenseRead:
        """UC-4.3 alt 3a: send back to the encoder with a comment; the budget stays reserved."""
        expense = ApprovalService._load_pending(db, expense_id, acting_user)
        try:
            expense.status = "RETURNED"
            expense.review_comment = comment.strip()
            expense.approved_by_id = acting_user.id
            expense.reviewed_at = datetime.now(timezone.utc)
            ActivityLogRepository.insert(
                db=db,
                action_type="EXPENSE_RETURNED",
                entity_name="expenses",
                entity_id=expense.id,
                user_id=acting_user.id,
                details={"project_id": expense.project_id, "comment": expense.review_comment},
                ip_address=client_ip,
                commit=False,
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        return ExpenseService.get_expense_by_id(db, expense_id)

    @staticmethod
    def reject(db: Session, expense_id: int, comment: str, acting_user: User, client_ip: str | None) -> ExpenseRead:
        """Final rejection: the expense stays on record but its amounts go back to the line-item balances."""
        expense = ApprovalService._load_pending(db, expense_id, acting_user)
        try:
            ExpenseService._apply_balance(list(expense.splits), sign=+1)
            expense.status = "REJECTED"
            expense.review_comment = comment.strip()
            expense.approved_by_id = acting_user.id
            expense.reviewed_at = datetime.now(timezone.utc)
            ActivityLogRepository.insert(
                db=db,
                action_type="EXPENSE_REJECTED",
                entity_name="expenses",
                entity_id=expense.id,
                user_id=acting_user.id,
                details={
                    "project_id": expense.project_id,
                    "comment": expense.review_comment,
                    "released": [
                        {"funding_source": s.funding_source, "line_item_id": s.line_item_id, "amount": str(s.allocated_amount)}
                        for s in expense.splits
                    ],
                },
                ip_address=client_ip,
                commit=False,
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        return ExpenseService.get_expense_by_id(db, expense_id)

    @staticmethod
    def batch_approve(db: Session, expense_ids: List[int], comment: str | None, acting_user: User, client_ip: str | None) -> BatchApproveResponse:
        """Approve several compliant expenses at once; flagged receipts are skipped (they need an individual override)."""
        results: List[BatchItemResult] = []
        for expense_id in dict.fromkeys(expense_ids):
            try:
                expense = ApprovalService._load_pending(db, expense_id, acting_user)
                if not expense.is_valid_receipt:
                    results.append(BatchItemResult(expense_id=expense_id, ok=False,
                                                   detail="Flagged receipt: open it and approve with an override justification."))
                    continue
                ApprovalService._approve(db, expense, ApproveRequest(comment=comment), acting_user, client_ip)
                db.commit()
                results.append(BatchItemResult(expense_id=expense_id, ok=True, detail="Approved"))
            except Exception as exc:
                db.rollback()
                detail = getattr(exc, "detail", None) or str(exc)
                results.append(BatchItemResult(expense_id=expense_id, ok=False, detail=str(detail)))
        approved = sum(1 for r in results if r.ok)
        return BatchApproveResponse(approved=approved, skipped=len(results) - approved, results=results)
