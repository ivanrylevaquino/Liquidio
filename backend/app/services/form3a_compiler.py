"""
DOST Form 3-A compiler (SDD DOSTForm3ACompiler, REQ-401).

Turns a saved LiquidationReport into the rows printed on the report:
  * DOST section: one row per DOST split, with Date, OR/Invoice No., Payee,
    Particulars, Line Item, Amount and a running Cumulative Total that starts
    from the amount already liquidated in earlier reports (balance forward);
  * line-item summary: approved DOST allotment, prior, this report, cumulative, balance;
  * CIT-U annex: counterpart splits listed separately (SRS UC-4.1 step 8).
Personal (NON_REIMBURSABLE) portions never appear (REQ-303).
The column set follows SRS UC-4.1 step 6; the team should compare the printed
layout with the official DOST template before submission.
"""
from collections import OrderedDict
from decimal import Decimal
from typing import List

from sqlalchemy.orm import Session

from backend.app.models.liquidation_report import LiquidationReport
from backend.app.repositories.line_item_budget_repository import LineItemBudgetRepository
from backend.app.repositories.report_repository import ReportRepository
from backend.app.services.report_narrative import period_in_words, template_narrative
from backend.app.schemas.report import (
    LineItemReportRow,
    ReportDetail,
    ReportItemRead,
    ReportSummary,
    ReportTotals,
)

IMPLEMENTING_AGENCY = "Cebu Institute of Technology - University"
ZERO = Decimal("0.00")


def report_summary(report: LiquidationReport) -> ReportSummary:
    return ReportSummary(
        id=report.id,
        project_id=report.project_id,
        report_number=report.report_number,
        period_start=report.period_start,
        period_end=report.period_end,
        total_disbursed_dost=report.total_disbursed_dost,
        total_citu_counterpart=report.total_citu_counterpart,
        generated_by=report.generated_by.full_name if report.generated_by else None,
        generated_at=report.generated_at,
    )


def _drive_link(expense) -> tuple[str | None, int | None]:
    receipts = sorted(expense.receipt_images, key=lambda r: r.id)
    for r in receipts:
        if r.gdrive_view_url:
            return r.gdrive_view_url, r.id
    return None, receipts[0].id if receipts else None


def compile_report(db: Session, report: LiquidationReport) -> ReportDetail:
    project = report.project
    items = sorted(report.items, key=lambda i: i.item_sequence_num)
    prior_total = Decimal(str(report.prior_cumulative_dost))

    dost_rows: List[ReportItemRead] = []
    citu_rows: List[ReportItemRead] = []
    warnings: List[str] = []
    running_dost = prior_total
    running_citu = ZERO
    this_by_line: "OrderedDict[int | None, Decimal]" = OrderedDict()
    missing_or = set()

    for item in items:
        split = item.split_allocation
        expense = item.expense
        amount = Decimal(str(item.claimed_amount))
        url, receipt_id = _drive_link(expense)
        if not expense.or_number:
            missing_or.add(expense.id)
        common = dict(
            expense_id=expense.id,
            expense_date=expense.expense_date,
            or_number=expense.or_number,
            payee=expense.vendor_name or "(blank)",
            particulars=expense.description or (split.line_item.category_name if split.line_item else ""),
            line_item_code=split.line_item.item_code if split.line_item else None,
            line_item_name=split.line_item.category_name if split.line_item else None,
            amount=amount,
            drive_url=url,
            receipt_id=receipt_id,
        )
        if split.funding_source == "DOST_REIMBURSABLE":
            running_dost += amount
            dost_rows.append(ReportItemRead(seq=len(dost_rows) + 1, cumulative=running_dost, **common))
            this_by_line[split.line_item_id] = this_by_line.get(split.line_item_id, ZERO) + amount
        elif split.funding_source == "CITU_COUNTERPART":
            running_citu += amount
            citu_rows.append(ReportItemRead(seq=len(citu_rows) + 1, cumulative=running_citu, **common))

    prior_by_line = ReportRepository.prior_dost_by_line_item(db, project.id, report.id)
    line_rows: List[LineItemReportRow] = []
    approved_total = ZERO
    for li in LineItemBudgetRepository.get_all_by_project(db, project.id):
        approved = Decimal(str(li.dost_allotment))
        approved_total += approved
        prior = prior_by_line.get(li.id, ZERO)
        this = this_by_line.get(li.id, ZERO)
        if approved == 0 and prior == 0 and this == 0:
            continue
        line_rows.append(LineItemReportRow(
            line_item_id=li.id,
            item_code=li.item_code,
            category_name=li.category_name,
            approved_dost=approved,
            prior_dost=prior,
            this_report=this,
            cumulative=prior + this,
            balance=approved - prior - this,
        ))
        if prior + this > approved:
            warnings.append(f"Cumulative DOST disbursement for '{li.item_code}' exceeds its approved allotment.")

    if missing_or:
        ids = ", ".join(f"#{i}" for i in sorted(missing_or))
        warnings.append(f"No OR/invoice number recorded for expense(s) {ids}.")
    missing_link = sorted({r.expense_id for r in dost_rows + citu_rows if not r.drive_url})
    if missing_link:
        warnings.append(
            "No Google Drive receipt link for expense(s) " + ", ".join(f"#{i}" for i in missing_link)
            + " (receipt not uploaded or not yet archived)."
        )

    dost_total = Decimal(str(report.total_disbursed_dost))
    detail = ReportDetail(
        summary=report_summary(report),
        project_code=project.project_code,
        project_title=project.title,
        funding_agency=project.funding_agency,
        implementing_agency=IMPLEMENTING_AGENCY,
        project_start=project.start_date,
        project_end=project.end_date,
        dost_items=dost_rows,
        citu_items=citu_rows,
        line_items=line_rows,
        totals=ReportTotals(
            dost_this_report=dost_total,
            prior_cumulative_dost=prior_total,
            cumulative_dost=prior_total + dost_total,
            approved_dost_budget=approved_total,
            balance_dost=approved_total - prior_total - dost_total,
            citu_this_report=Decimal(str(report.total_citu_counterpart)),
            item_count=len(dost_rows),
            annex_count=len(citu_rows),
        ),
        warnings=warnings,
        period_label=period_in_words(report.period_start, report.period_end),
    )
    detail.summary_text = template_narrative(detail)
    return detail
