from decimal import Decimal
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from typing import List, Dict
from backend.app.models.line_item_budget import LineItemBudget
from backend.app.models.split_allocation import SplitAllocation
from backend.app.models.expense import Expense

class LineItemBudgetRepository:
    """
    Data access repository for LineItemBudget entities.
    Enforces project-scoped queries and computes spent allocations.
    """
    @staticmethod
    def get_by_id(db: Session, item_id: int) -> LineItemBudget | None:
        return db.get(LineItemBudget, item_id)

    @staticmethod
    def get_by_project_and_id(db: Session, project_id: int, item_id: int) -> LineItemBudget | None:
        stmt = select(LineItemBudget).where(
            LineItemBudget.project_id == project_id,
            LineItemBudget.id == item_id
        )
        return db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def get_by_project_and_code(db: Session, project_id: int, item_code: str) -> LineItemBudget | None:
        stmt = select(LineItemBudget).where(
            LineItemBudget.project_id == project_id,
            func.lower(LineItemBudget.item_code) == item_code.lower().strip()
        )
        return db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def get_all_by_project(db: Session, project_id: int) -> List[LineItemBudget]:
        stmt = (
            select(LineItemBudget)
            .where(LineItemBudget.project_id == project_id)
            .order_by(LineItemBudget.id)
        )
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def get_spent_amounts(db: Session, line_item_id: int) -> Dict[str, Decimal]:
        """
        Aggregate spent amounts from split_allocations charged to this line item.
        Splits of REJECTED expenses no longer consume the budget.
        Returns dict with spent_dost and spent_citu.
        """
        def _sum(source: str) -> Decimal:
            stmt = (
                select(func.coalesce(func.sum(SplitAllocation.allocated_amount), 0))
                .join(Expense, Expense.id == SplitAllocation.expense_id)
                .where(
                    SplitAllocation.line_item_id == line_item_id,
                    SplitAllocation.funding_source == source,
                    Expense.status != "REJECTED",
                )
            )
            return Decimal(str(db.execute(stmt).scalar()))

        spent_dost = _sum("DOST_REIMBURSABLE")
        spent_citu = _sum("CITU_COUNTERPART")

        return {
            "spent_dost": spent_dost,
            "spent_citu": spent_citu
        }

    @staticmethod
    def create(db: Session, item: LineItemBudget) -> LineItemBudget:
        db.add(item)
        db.commit()
        db.refresh(item)
        return item

    @staticmethod
    def update(db: Session, item: LineItemBudget) -> LineItemBudget:
        db.commit()
        db.refresh(item)
        return item
