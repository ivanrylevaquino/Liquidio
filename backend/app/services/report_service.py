from datetime import datetime, timezone
from decimal import Decimal
from typing import List

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.app.adapters.report_exporters import export_pdf, export_xlsx
from backend.app.models.liquidation_report import LiquidationReport
from backend.app.models.report_expense_item import ReportExpenseItem
from backend.app.models.user import User
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.repositories.expense_repository import ExpenseRepository
from backend.app.repositories.project_repository import ProjectRepository
from backend.app.repositories.report_repository import ReportRepository
from backend.app.schemas.report import (
    EligibleExpense,
    EligibleExpensesResponse,
    ReportDetail,
    ReportGenerateRequest,
    ReportSummary,
)
from backend.app.services.form3a_compiler import compile_report, report_summary

ZERO = Decimal("0.00")


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _seconds_since(start: datetime | None) -> int | None:
    start = _as_utc(start)
    if start is None:
        return None
    seconds = int((datetime.now(timezone.utc) - start).total_seconds())
    return seconds if 0 <= seconds <= 7 * 24 * 3600 else None


class ReportService:
    """
    UC-4.1: tick approved expenses for a period and compile DOST Form 3-A.
    The report record, its items and the LIQUIDATED status of the expenses are
    saved in one transaction together with the REPORT_GENERATED log entry.
    """

    @staticmethod
    def _project(db: Session, project_id: int):
        project = ProjectRepository.get_by_id(db, project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project with ID {project_id} not found.")
        return project

    @staticmethod
    def eligible(db: Session, project_id: int, period_start, period_end) -> EligibleExpensesResponse:
        ReportService._project(db, project_id)
        if period_end < period_start:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Period end must be on or after period start.")
        rows: List[EligibleExpense] = []
        for e in ExpenseRepository.get_eligible_for_report(db, project_id, period_start, period_end):
            dost = sum((Decimal(str(s.allocated_amount)) for s in e.splits if s.funding_source == "DOST_REIMBURSABLE"), ZERO)
            citu = sum((Decimal(str(s.allocated_amount)) for s in e.splits if s.funding_source == "CITU_COUNTERPART"), ZERO)
            personal = sum((Decimal(str(s.allocated_amount)) for s in e.splits if s.funding_source == "NON_REIMBURSABLE"), ZERO)
            codes = sorted({s.line_item.item_code for s in e.splits if s.line_item})
            drive = next((r.gdrive_view_url for r in e.receipt_images if r.gdrive_view_url), None)
            problems = []
            if not e.is_valid_receipt and not e.invalid_override_reason:
                problems.append("Flagged receipt without approver override")
            if dost == 0 and citu == 0:
                problems.append("No DOST or CIT-U portion to report")
            rows.append(EligibleExpense(
                expense_id=e.id,
                expense_date=e.expense_date,
                vendor_name=e.vendor_name,
                or_number=e.or_number,
                description=e.description,
                line_items=", ".join(codes),
                dost_amount=dost,
                citu_amount=citu,
                non_reimbursable_amount=personal,
                drive_url=drive,
                receipt_ids=[r.id for r in e.receipt_images],
                is_valid_receipt=e.is_valid_receipt,
                invalid_override_reason=e.invalid_override_reason,
                compliant=not problems,
                problems=problems,
            ))
        return EligibleExpensesResponse(project_id=project_id, period_start=period_start, period_end=period_end, items=rows)

    @staticmethod
    def generate(db: Session, project_id: int, body: ReportGenerateRequest, acting_user: User, client_ip: str | None) -> ReportDetail:
        project = ReportService._project(db, project_id)
        if body.period_end < body.period_start:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Period end must be on or after period start.")
        ids = list(dict.fromkeys(body.expense_ids))
        expenses = ExpenseRepository.get_by_ids(db, project_id, ids)
        found = {e.id: e for e in expenses}

        problems: List[str] = []
        for expense_id in ids:
            e = found.get(expense_id)
            if e is None:
                problems.append(f"#{expense_id} is not an expense of this project")
                continue
            if e.status != "APPROVED":
                problems.append(f"#{e.id} is {e.status}, not APPROVED")
            if not (body.period_start <= e.expense_date <= body.period_end):
                problems.append(f"#{e.id} is dated {e.expense_date.isoformat()}, outside the reporting period")
            if not e.is_valid_receipt and not e.invalid_override_reason:
                problems.append(f"#{e.id} has a flagged receipt without an approver override")
            if not any(s.funding_source in ("DOST_REIMBURSABLE", "CITU_COUNTERPART") for s in e.splits):
                problems.append(f"#{e.id} has no DOST or CIT-U portion")
        if problems:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot compile the report: " + "; ".join(problems) + ". Deselect these items or resolve them first.",
            )

        seq = ReportRepository.count_by_project(db, project_id) + 1
        number = f"{project.project_code}-LR-{body.period_end:%Y}-{seq:02d}"
        while ReportRepository.number_exists(db, number):
            seq += 1
            number = f"{project.project_code}-LR-{body.period_end:%Y}-{seq:02d}"

        ordered = sorted(expenses, key=lambda e: (e.expense_date, e.id))
        try:
            prior = ReportRepository.prior_dost_total(db, project_id)
            report = LiquidationReport(
                project_id=project_id,
                report_number=number,
                period_start=body.period_start,
                period_end=body.period_end,
                total_disbursed_dost=ZERO,
                total_citu_counterpart=ZERO,
                prior_cumulative_dost=prior,
                generated_by_id=acting_user.id,
                report_started_at=_as_utc(body.report_started_at),
            )
            db.add(report)
            db.flush()

            total_dost = total_citu = ZERO
            seq_num = 0
            for e in ordered:
                for split in sorted(e.splits, key=lambda s: s.id):
                    if split.funding_source not in ("DOST_REIMBURSABLE", "CITU_COUNTERPART"):
                        continue  # personal portions are never claimed (REQ-303)
                    amount = Decimal(str(split.allocated_amount))
                    seq_num += 1
                    db.add(ReportExpenseItem(
                        report_id=report.id,
                        expense_id=e.id,
                        split_allocation_id=split.id,
                        claimed_amount=amount,
                        item_sequence_num=seq_num,
                    ))
                    if split.funding_source == "DOST_REIMBURSABLE":
                        total_dost += amount
                    else:
                        total_citu += amount
                e.status = "LIQUIDATED"
            report.total_disbursed_dost = total_dost
            report.total_citu_counterpart = total_citu

            ActivityLogRepository.insert(
                db=db,
                action_type="REPORT_GENERATED",
                entity_name="liquidation_reports",
                entity_id=report.id,
                user_id=acting_user.id,
                details={
                    "project_id": project_id,
                    "report_number": number,
                    "period_start": body.period_start.isoformat(),
                    "period_end": body.period_end.isoformat(),
                    "expense_ids": [e.id for e in ordered],
                    "total_disbursed_dost": str(total_dost),
                    "total_citu_counterpart": str(total_citu),
                    "prior_cumulative_dost": str(prior),
                    "report_started_at": body.report_started_at.isoformat() if body.report_started_at else None,
                    "seconds_since_start": _seconds_since(body.report_started_at),
                },
                ip_address=client_ip,
                commit=False,
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        return ReportService.detail(db, report.id)

    @staticmethod
    def _load(db: Session, report_id: int) -> LiquidationReport:
        report = ReportRepository.get_by_id(db, report_id)
        if not report:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Report with ID {report_id} not found.")
        return report

    @staticmethod
    def detail(db: Session, report_id: int) -> ReportDetail:
        db.expire_all()
        return compile_report(db, ReportService._load(db, report_id))

    @staticmethod
    def list_reports(db: Session, project_id: int) -> List[ReportSummary]:
        ReportService._project(db, project_id)
        return [report_summary(r) for r in ReportRepository.list_by_project(db, project_id)]

    @staticmethod
    def export(db: Session, report_id: int, fmt: str, acting_user: User, client_ip: str | None) -> tuple[bytes, str, str]:
        fmt = fmt.lower()
        if fmt not in ("xlsx", "pdf"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Format must be xlsx or pdf.")
        report = ReportService._load(db, report_id)
        compiled = compile_report(db, report)
        data = export_xlsx(compiled) if fmt == "xlsx" else export_pdf(compiled)
        ActivityLogRepository.insert(
            db=db,
            action_type="REPORT_EXPORTED",
            entity_name="liquidation_reports",
            entity_id=report.id,
            user_id=acting_user.id,
            details={
                "format": fmt,
                "report_number": report.report_number,
                "report_started_at": report.report_started_at.isoformat() if report.report_started_at else None,
                "seconds_since_start": _seconds_since(report.report_started_at),
            },
            ip_address=client_ip,
        )
        media = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if fmt == "xlsx" else "application/pdf"
        )
        return data, media, f"{report.report_number}.{fmt}"
