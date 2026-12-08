from decimal import Decimal
from typing import List
from pydantic import BaseModel, Field


class LineItemUtilization(BaseModel):
    line_item_id: int
    item_code: str
    category_name: str
    dost_allotment: Decimal
    citu_allotment: Decimal
    used_dost: Decimal
    used_citu: Decimal
    pending_dost: Decimal
    pending_citu: Decimal
    remaining_dost: Decimal
    remaining_citu: Decimal
    pct_dost: float | None
    pct_citu: float | None
    pct_total: float | None
    status: str  # OK, WARNING (>= 80% used), OVER (spent more than allotted)


class MonthlySpend(BaseModel):
    month: str
    dost: Decimal
    citu: Decimal


class BudgetTotals(BaseModel):
    approved_dost: Decimal
    approved_citu: Decimal
    used_dost: Decimal
    used_citu: Decimal
    pending_dost: Decimal
    pending_citu: Decimal
    liquidated_dost: Decimal
    remaining_dost: Decimal
    remaining_citu: Decimal
    non_reimbursable: Decimal
    pct_dost: float | None
    pct_citu: float | None
    pct_total: float | None


class BudgetSummaryResponse(BaseModel):
    project_id: int
    project_code: str
    title: str
    start_date: str
    end_date: str
    total_dost_budget: Decimal
    total_citu_budget: Decimal
    timeline_elapsed_pct: float
    totals: BudgetTotals
    items: List[LineItemUtilization]
    monthly: List[MonthlySpend]
    expense_counts: dict
    warnings: List[str] = Field(default_factory=list)
