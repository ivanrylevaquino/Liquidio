from datetime import date
from typing import List, Sequence
from sqlalchemy import select, desc, func
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.app.models.expense import Expense
from backend.app.models.split_allocation import SplitAllocation


def _with_children(stmt):
    return stmt.options(
        selectinload(Expense.splits).joinedload(SplitAllocation.line_item),
        selectinload(Expense.receipt_images),
        joinedload(Expense.encoded_by),
        joinedload(Expense.approved_by),
    )


class ExpenseRepository:
    """
    Data access repository for Expense entities.
    Every query is scoped by project_id unless it explicitly spans projects
    (the approval queue).
    """
    @staticmethod
    def get_by_id(db: Session, expense_id: int) -> Expense | None:
        stmt = _with_children(select(Expense)).where(Expense.id == expense_id)
        return db.execute(stmt).unique().scalar_one_or_none()

    @staticmethod
    def get_by_project_and_id(db: Session, project_id: int, expense_id: int) -> Expense | None:
        stmt = _with_children(select(Expense)).where(
            Expense.project_id == project_id,
            Expense.id == expense_id
        )
        return db.execute(stmt).unique().scalar_one_or_none()

    @staticmethod
    def get_all_by_project(
        db: Session,
        project_id: int,
        skip: int = 0,
        limit: int = 100,
        status: str | None = None,
    ) -> List[Expense]:
        stmt = _with_children(select(Expense)).where(Expense.project_id == project_id)
        if status:
            stmt = stmt.where(Expense.status == status)
        stmt = stmt.order_by(desc(Expense.expense_date), desc(Expense.id)).offset(skip).limit(limit)
        return list(db.execute(stmt).unique().scalars().all())

    @staticmethod
    def count_by_project(db: Session, project_id: int, status: str | None = None) -> int:
        stmt = select(func.count(Expense.id)).where(Expense.project_id == project_id)
        if status:
            stmt = stmt.where(Expense.status == status)
        return db.execute(stmt).scalar() or 0

    @staticmethod
    def count_by_status(db: Session, project_id: int | None = None) -> dict:
        stmt = select(Expense.status, func.count(Expense.id)).group_by(Expense.status)
        if project_id:
            stmt = stmt.where(Expense.project_id == project_id)
        return {status: count for status, count in db.execute(stmt).all()}

    @staticmethod
    def get_queue(
        db: Session,
        status: str,
        project_id: int | None = None,
        limit: int = 200,
    ) -> List[Expense]:
        stmt = _with_children(select(Expense)).where(Expense.status == status)
        if project_id:
            stmt = stmt.where(Expense.project_id == project_id)
        stmt = stmt.order_by(Expense.created_at, Expense.id).limit(limit)
        return list(db.execute(stmt).unique().scalars().all())

    @staticmethod
    def get_by_ids(db: Session, project_id: int, expense_ids: Sequence[int]) -> List[Expense]:
        if not expense_ids:
            return []
        stmt = _with_children(select(Expense)).where(Expense.project_id == project_id, Expense.id.in_(list(expense_ids)))
        return list(db.execute(stmt).unique().scalars().all())

    @staticmethod
    def get_eligible_for_report(db: Session, project_id: int, period_start: date, period_end: date) -> List[Expense]:
        stmt = _with_children(select(Expense)).where(
            Expense.project_id == project_id,
            Expense.status == "APPROVED",
            Expense.expense_date >= period_start,
            Expense.expense_date <= period_end,
        ).order_by(Expense.expense_date, Expense.id)
        return list(db.execute(stmt).unique().scalars().all())

    @staticmethod
    def find_duplicates(
        db: Session, project_id: int, or_number: str, vendor_name: str, exclude_id: int | None = None
    ) -> List[int]:
        """Expenses in the project with the same OR/invoice number and vendor (not rejected)."""
        stmt = select(Expense.id).where(
            Expense.project_id == project_id,
            func.lower(Expense.or_number) == or_number.strip().lower(),
            func.lower(Expense.vendor_name) == vendor_name.strip().lower(),
            Expense.status != "REJECTED",
        )
        if exclude_id is not None:
            stmt = stmt.where(Expense.id != exclude_id)
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def get_all_for_project_summary(db: Session, project_id: int) -> List[Expense]:
        stmt = _with_children(select(Expense)).where(Expense.project_id == project_id)
        return list(db.execute(stmt).unique().scalars().all())
