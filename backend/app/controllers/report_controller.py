from datetime import date
from typing import List

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user, require_roles, client_ip_of, ROLE_ENCODER, ROLE_APPROVER
from backend.app.models.user import User
from backend.app.schemas.insights import InsightsResponse
from backend.app.schemas.report import (
    EligibleExpensesResponse,
    ReportDetail,
    ReportGenerateRequest,
    ReportSummary,
)
from backend.app.services.insights_service import InsightsService
from backend.app.services.report_service import ReportService

router = APIRouter(tags=["Liquidation Reports"])

# Form 3-A generation/export/insights: ENCODER and APPROVER only (ADMIN gets 403).
form_3a_users = require_roles(ROLE_ENCODER, ROLE_APPROVER)


@router.get("/api/projects/{project_id}/reports/eligible", response_model=EligibleExpensesResponse)
def eligible_expenses(
    project_id: int,
    period_start: date,
    period_end: date,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """UC-4.1 step 2: approved, not-yet-liquidated expenses in the period, with compliance status."""
    return ReportService.eligible(db, project_id, period_start, period_end)


@router.post("/api/projects/{project_id}/reports", response_model=ReportDetail, status_code=201)
def generate_report(
    project_id: int,
    body: ReportGenerateRequest,
    request: Request,
    current_user: User = Depends(form_3a_users),
    db: Session = Depends(get_db),
):
    """UC-4.1: compile DOST Form 3-A from the ticked expenses (with CIT-U annex) and save the report."""
    return ReportService.generate(db, project_id, body, current_user, client_ip_of(request))


@router.get("/api/projects/{project_id}/reports", response_model=List[ReportSummary])
def list_reports(project_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Liquidation reports already generated for the project, newest first."""
    return ReportService.list_reports(db, project_id)


@router.get("/api/reports/{report_id}", response_model=ReportDetail)
def get_report(report_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Compiled Form 3-A rows, line-item summary, CIT-U annex and items to check."""
    return ReportService.detail(db, report_id)


@router.get("/api/reports/{report_id}/export")
def export_report(
    report_id: int,
    request: Request,
    format: str = "xlsx",
    current_user: User = Depends(form_3a_users),
    db: Session = Depends(get_db),
):
    """Download the report as .xlsx or .pdf with Google Drive receipt links. Logged as REPORT_EXPORTED (KPI K1)."""
    data, media, filename = ReportService.export(db, report_id, format, current_user, client_ip_of(request))
    return Response(content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/api/reports/{report_id}/insights", response_model=InsightsResponse)
def report_insights(
    report_id: int,
    request: Request,
    current_user: User = Depends(form_3a_users),
    db: Session = Depends(get_db),
):
    """
    Optional UC-5.1: executive narrative and chart data for a report. Uses the Gemini
    API when GEMINI_API_KEY is set, otherwise (or on any failure) a deterministic template.
    """
    return InsightsService.generate(db, report_id, current_user, client_ip_of(request))
