from decimal import Decimal
from typing import List
from pydantic import BaseModel


class ChartBar(BaseModel):
    item_code: str
    category_name: str
    approved_dost: Decimal
    cumulative_dost: Decimal
    this_report: Decimal


class InsightsResponse(BaseModel):
    report_id: int
    source: str  # "gemini" or "template"
    narrative: str
    budget_vs_actual: List[ChartBar]
    dost_total: Decimal
    citu_total: Decimal
    notes: List[str] = []
