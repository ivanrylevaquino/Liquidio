from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Dict

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.app.repositories.expense_repository import ExpenseRepository
from backend.app.repositories.line_item_budget_repository import LineItemBudgetRepository
from backend.app.repositories.project_repository import ProjectRepository
from backend.app.schemas.budget_summary import (
    BudgetSummaryResponse,
    BudgetTotals,
    LineItemUtilization,
    MonthlySpend,
)

ZERO = Decimal("0.00")
WARNING_PCT = 80.0
PENDING = ("PENDING_REVIEW", "RETURNED")


def _pct(used: Decimal, allotted: Decimal) -> float | None:
    """Percent of the allotment used; None when nothing was allotted (status shows OVER if spent anyway)."""
    if allotted > 0:
        return round(float(used / allotted * 100), 1)
    return None


def _status(used_dost, dost, used_citu, citu) -> str:
    if used_dost > dost or used_citu > citu:
        return "OVER"
    pcts = [p for p in (_pct(used_dost, dost), _pct(used_citu, citu)) if p is not None]
    return "WARNING" if pcts and max(pcts) >= WARNING_PCT else "OK"


class BudgetSummaryService:
    """
    UC-1.3 / SDD LedgerAggregationService: budget-versus-actual per line item.
    "Used" counts every non-rejected expense (pending, approved and liquidated),
    which is what the remaining balances already reflect; pending amounts are
    also shown separately so the Project Head sees what is not yet approved.
    """

    @staticmethod
    def summary(db: Session, project_id: int, today: date | None = None) -> BudgetSummaryResponse:
        project = ProjectRepository.get_by_id(db, project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project with ID {project_id} not found.")
        items = LineItemBudgetRepository.get_all_by_project(db, project_id)
        expenses = ExpenseRepository.get_all_for_project_summary(db, project_id)

        used: Dict[int, Dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
        monthly: Dict[str, Dict[str, Decimal]] = defaultdict(lambda: {"dost": ZERO, "citu": ZERO})
        counts: Dict[str, int] = defaultdict(int)
        non_reimbursable = ZERO
        liquidated_dost = ZERO

        for expense in expenses:
            counts[expense.status] += 1
            if expense.status == "REJECTED":
                continue
            month = expense.expense_date.strftime("%Y-%m")
            for split in expense.splits:
                amount = Decimal(str(split.allocated_amount))
                if split.funding_source == "NON_REIMBURSABLE":
                    non_reimbursable += amount
                    continue
                key = "dost" if split.funding_source == "DOST_REIMBURSABLE" else "citu"
                if split.line_item_id is not None:
                    used[split.line_item_id][key] += amount
                    if expense.status in PENDING:
                        used[split.line_item_id][f"pending_{key}"] += amount
                monthly[month][key] += amount
                if key == "dost" and expense.status == "LIQUIDATED":
                    liquidated_dost += amount

        rows = []
        totals = defaultdict(lambda: ZERO)
        warnings = []
        for item in items:
            dost, citu = Decimal(str(item.dost_allotment)), Decimal(str(item.citu_allotment))
            u = used[item.id]
            used_dost, used_citu = u["dost"], u["citu"]
            row_status = _status(used_dost, dost, used_citu, citu)
            rows.append(LineItemUtilization(
                line_item_id=item.id,
                item_code=item.item_code,
                category_name=item.category_name,
                dost_allotment=dost,
                citu_allotment=citu,
                used_dost=used_dost,
                used_citu=used_citu,
                pending_dost=u["pending_dost"],
                pending_citu=u["pending_citu"],
                remaining_dost=dost - used_dost,
                remaining_citu=citu - used_citu,
                pct_dost=_pct(used_dost, dost),
                pct_citu=_pct(used_citu, citu),
                pct_total=_pct(used_dost + used_citu, dost + citu),
                status=row_status,
            ))
            if row_status == "OVER":
                warnings.append(f"Line item '{item.item_code}' ({item.category_name}) is over its approved allotment.")
            for k, v in (("dost", dost), ("citu", citu), ("used_dost", used_dost), ("used_citu", used_citu),
                         ("pending_dost", u["pending_dost"]), ("pending_citu", u["pending_citu"])):
                totals[k] += v

        today = today or date.today()
        span = (project.end_date - project.start_date).days or 1
        elapsed = min(max((today - project.start_date).days, 0), span)

        return BudgetSummaryResponse(
            project_id=project.id,
            project_code=project.project_code,
            title=project.title,
            start_date=project.start_date.isoformat(),
            end_date=project.end_date.isoformat(),
            total_dost_budget=project.total_dost_budget,
            total_citu_budget=project.total_citu_budget,
            timeline_elapsed_pct=round(elapsed / span * 100, 1),
            totals=BudgetTotals(
                approved_dost=totals["dost"],
                approved_citu=totals["citu"],
                used_dost=totals["used_dost"],
                used_citu=totals["used_citu"],
                pending_dost=totals["pending_dost"],
                pending_citu=totals["pending_citu"],
                liquidated_dost=liquidated_dost,
                remaining_dost=totals["dost"] - totals["used_dost"],
                remaining_citu=totals["citu"] - totals["used_citu"],
                non_reimbursable=non_reimbursable,
                pct_dost=_pct(totals["used_dost"], totals["dost"]),
                pct_citu=_pct(totals["used_citu"], totals["citu"]),
                pct_total=_pct(totals["used_dost"] + totals["used_citu"], totals["dost"] + totals["citu"]),
            ),
            items=rows,
            monthly=[MonthlySpend(month=m, dost=v["dost"], citu=v["citu"]) for m, v in sorted(monthly.items())],
            expense_counts=dict(counts),
            warnings=warnings,
        )
