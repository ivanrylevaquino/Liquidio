from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user, require_roles, client_ip_of, ROLE_ADMIN, ROLE_APPROVER
from backend.app.models.user import User
from backend.app.schemas.kpi import (
    BaselinesResponse,
    BaselinesUpdate,
    KpiEventRequest,
    KpiEventResponse,
    KpiSummary,
    SusResult,
    SusSubmit,
    SusSummary,
)
from backend.app.services.kpi_service import KpiService, SusService

router = APIRouter(tags=["Evaluation (KPIs & SUS)"])


@router.post("/api/kpi/events", response_model=KpiEventResponse, status_code=201)
def record_kpi_event(
    body: KpiEventRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """REQ-405: log ENCODING_STARTED or REPORT_STARTED and return the server time stamp to send back on save."""
    return KpiService.record_event(db, body.event_type, body.project_id, current_user, client_ip_of(request))


@router.get("/api/kpi/summary", response_model=KpiSummary)
def kpi_summary(
    project_id: int | None = None,
    current_user: User = Depends(require_roles(ROLE_APPROVER, ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """KPI read-out from the activity log (SDD Table 4.2: K1, K2, K5, K8, K9, K10, K15)."""
    return KpiService.summary(db, project_id)


@router.post("/api/sus", response_model=SusResult, status_code=201)
def submit_sus(body: SusSubmit, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Submit one System Usability Scale questionnaire (ten 1-5 answers)."""
    return SusService.submit(db, body.answers, body.comment, current_user)


@router.get("/api/sus/summary", response_model=SusSummary)
def sus_summary(
    current_user: User = Depends(require_roles(ROLE_APPROVER, ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Aggregated SUS results against the SUS >= 70 target (no individual names shown)."""
    return SusService.summary(db)


@router.get("/api/kpi/baselines", response_model=BaselinesResponse)
def get_baselines(
    current_user: User = Depends(require_roles(ROLE_APPROVER, ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Timed-simulation results (SDD Table 4.3) and As-Is baselines for K1/K2."""
    return KpiService.get_baselines(db)


@router.put("/api/kpi/baselines", response_model=BaselinesResponse)
def save_baselines(
    body: BaselinesUpdate,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_APPROVER, ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Save the minutes measured in the timed simulation. Logged as BASELINES_UPDATED."""
    return KpiService.save_baselines(db, body, current_user, client_ip_of(request))
