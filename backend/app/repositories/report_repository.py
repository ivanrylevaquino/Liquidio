from decimal import Decimal
from typing import Dict, List
from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.app.models.expense import Expense
from backend.app.models.liquidation_report import LiquidationReport
from backend.app.models.report_expense_item import ReportExpenseItem
from backend.app.models.split_allocation import SplitAllocation


class ReportRepository:
    """Data access for DOST Form 3-A liquidation reports (REQ-401)."""

    @staticmethod
    def get_by_id(db: Session, report_id: int) -> LiquidationReport | None:
        stmt = (
            select(LiquidationReport)
            .options(
                joinedload(LiquidationReport.project),
                joinedload(LiquidationReport.generated_by),
                selectinload(LiquidationReport.items)
                .joinedload(ReportExpenseItem.split_allocation)
                .joinedload(SplitAllocation.line_item),
                selectinload(LiquidationReport.items)
                .joinedload(ReportExpenseItem.expense)
                .selectinload(Expense.receipt_images),
            )
            .where(LiquidationReport.id == report_id)
        )
        return db.execute(stmt).unique().scalar_one_or_none()

    @staticmethod
    def list_by_project(db: Session, project_id: int) -> List[LiquidationReport]:
        stmt = (
            select(LiquidationReport)
            .options(joinedload(LiquidationReport.generated_by))
            .where(LiquidationReport.project_id == project_id)
            .order_by(desc(LiquidationReport.generated_at), desc(LiquidationReport.id))
        )
        return list(db.execute(stmt).unique().scalars().all())

    @staticmethod
    def count_by_project(db: Session, project_id: int) -> int:
        stmt = select(func.count(LiquidationReport.id)).where(LiquidationReport.project_id == project_id)
        return db.execute(stmt).scalar() or 0

    @staticmethod
    def number_exists(db: Session, report_number: str) -> bool:
        stmt = select(LiquidationReport.id).where(LiquidationReport.report_number == report_number)
        return db.execute(stmt).first() is not None

    @staticmethod
    def prior_dost_total(db: Session, project_id: int, before_report_id: int | None = None) -> Decimal:
        stmt = select(func.coalesce(func.sum(LiquidationReport.total_disbursed_dost), 0)).where(
            LiquidationReport.project_id == project_id
        )
        if before_report_id is not None:
            stmt = stmt.where(LiquidationReport.id < before_report_id)
        return Decimal(str(db.execute(stmt).scalar()))

    @staticmethod
    def prior_dost_by_line_item(db: Session, project_id: int, before_report_id: int) -> Dict[int, Decimal]:
        """DOST amounts already liquidated per line item in this project's earlier reports."""
        stmt = (
            select(SplitAllocation.line_item_id, func.sum(ReportExpenseItem.claimed_amount))
            .join(SplitAllocation, SplitAllocation.id == ReportExpenseItem.split_allocation_id)
            .join(LiquidationReport, LiquidationReport.id == ReportExpenseItem.report_id)
            .where(
                LiquidationReport.project_id == project_id,
                LiquidationReport.id < before_report_id,
                SplitAllocation.funding_source == "DOST_REIMBURSABLE",
            )
            .group_by(SplitAllocation.line_item_id)
        )
        return {li: Decimal(str(total)) for li, total in db.execute(stmt).all()}
