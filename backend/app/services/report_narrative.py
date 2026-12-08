"""
Plain-language summary of a compiled liquidation report (REQ-401 readability, REQ-408 fallback).
Deterministic: built only from the report's own figures, so it is safe to print on the report.
"""
from datetime import date
from decimal import Decimal

from backend.app.schemas.report import ReportDetail


def period_in_words(start: date, end: date) -> str:
    """'1 February – 30 June 2026' (or with both years when the period spans two)."""
    if start.year == end.year:
        return f"{start.day} {start:%B} – {end.day} {end:%B %Y}"
    return f"{start.day} {start:%B %Y} – {end.day} {end:%B %Y}"


def _php(value) -> str:
    return f"PHP {Decimal(value):,.2f}"


def template_narrative(r: ReportDetail) -> str:
    t, s = r.totals, r.summary
    pct = (t.cumulative_dost / t.approved_dost_budget * 100) if t.approved_dost_budget > 0 else None
    p1 = (
        f"Liquidation report {s.report_number} for project {r.project_code} ({r.project_title}) covers "
        f"{period_in_words(s.period_start, s.period_end)}. It claims {_php(t.dost_this_report)} in "
        f"DOST-reimbursable expenses across {t.item_count} item(s), bringing cumulative DOST disbursements to "
        f"{_php(t.cumulative_dost)}"
        + (f" of the {_php(t.approved_dost_budget)} approved ({pct:.1f}% used), leaving {_php(t.balance_dost)}." if pct is not None else ".")
    )
    top = sorted((li for li in r.line_items if li.this_report > 0), key=lambda li: li.this_report, reverse=True)[:3]
    if top:
        parts = ", ".join(f"{li.item_code} {li.category_name} ({_php(li.this_report)})" for li in top)
        p2 = f"The largest DOST line items in this report are {parts}."
    else:
        p2 = "This report has no DOST-reimbursable items."
    p2 += (
        f" CIT-U counterpart expenses of {_php(t.citu_this_report)} across {t.annex_count} item(s) are listed in the "
        f"annex and are not claimed from DOST."
    )
    high = [li for li in r.line_items if li.approved_dost > 0 and li.cumulative / li.approved_dost >= Decimal("0.8")]
    over = [li for li in r.line_items if li.cumulative > li.approved_dost]
    if over:
        p3 = "Budget health: " + ", ".join(li.item_code for li in over) + " exceed their approved DOST allotment and need a realignment or justification."
    elif high:
        p3 = "Budget health: " + ", ".join(f"{li.item_code} ({li.cumulative / li.approved_dost * 100:.0f}% used)" for li in high) + " are close to their approved DOST allotment."
    else:
        p3 = "Budget health: all line items remain below 80% of their approved DOST allotment."
    if r.warnings:
        p3 += f" {len(r.warnings)} item(s) should be checked before submission (see the report notes)."
    return "\n\n".join([p1, p2, p3])


