from fastapi import APIRouter, Depends, File, Request, UploadFile
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import (
    get_current_user,
    require_roles,
    client_ip_of,
    ROLE_ADMIN,
    ROLE_ENCODER,
)
from backend.app.models.user import User
from backend.app.schemas.expense import (
    ExpenseCreate,
    ExpenseRead,
    ExpenseUpdate,
    ManualExpenseCreate,
    ManualExpenseResponse,
    ProjectExpensesListResponse,
)
from backend.app.services.expense_service import ExpenseService

router = APIRouter(tags=["Expenses"])

encoders = require_roles(ROLE_ENCODER, ROLE_ADMIN)


@router.post("/api/expenses", response_model=ManualExpenseResponse, status_code=201)
def create_expense(
    expense_in: ExpenseCreate,
    request: Request,
    current_user: User = Depends(encoders),
    db: Session = Depends(get_db),
):
    """
    UC-1.2 / UC-2.2 / UC-3.2: Save a manual or OCR-confirmed expense with one or more
    split portions (DOST, CIT-U, personal). Portions must sum to the total; overriding
    a rule-based suggestion requires a justification. Runs compliance checks, deducts
    line-item balances, links the scanned receipt and logs everything in one transaction.
    """
    return ExpenseService.create_expense(db, expense_in, current_user, client_ip_of(request))


@router.post("/api/expenses/manual", response_model=ManualExpenseResponse, status_code=201)
def create_manual_expense(
    expense_in: ManualExpenseCreate,
    request: Request,
    current_user: User = Depends(encoders),
    db: Session = Depends(get_db)
):
    """
    UC-1.2: Record a manual expense with a single 100% funding allocation,
    deduct remaining line-item balance, run validation flags, and log EXPENSE_CREATED.
    """
    return ExpenseService.create_manual_expense(
        db=db,
        expense_in=expense_in,
        acting_user=current_user,
        client_ip=client_ip_of(request),
    )


@router.put("/api/expenses/{expense_id}", response_model=ManualExpenseResponse)
def update_expense(
    expense_id: int,
    expense_in: ExpenseUpdate,
    request: Request,
    current_user: User = Depends(encoders),
    db: Session = Depends(get_db),
):
    """Edit a pending or returned expense (encoder or admin). Logged as EXPENSE_UPDATED with before/after values."""
    return ExpenseService.update_expense(db, expense_id, expense_in, current_user, client_ip_of(request))


@router.post("/api/expenses/{expense_id}/receipts", response_model=ManualExpenseResponse, status_code=201)
async def attach_receipt(
    expense_id: int,
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(encoders),
    db: Session = Depends(get_db),
):
    """Attach a receipt photo to an existing expense; it is archived like a scanned receipt."""
    data = await file.read()
    return ExpenseService.attach_receipt(db, expense_id, data, file.filename or "receipt", current_user, client_ip_of(request))


@router.get("/api/expenses/{expense_id}", response_model=ExpenseRead)
def get_expense(
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve one expense with its splits, receipts and stored validation result."""
    return ExpenseService.get_expense_by_id(db, expense_id)


@router.get("/api/projects/{project_id}/expenses", response_model=ProjectExpensesListResponse)
def list_project_expenses(
    project_id: int,
    skip: int = 0,
    limit: int = 100,
    status: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List all expenses scoped to a specific project (optionally filtered by status)."""
    return ExpenseService.list_expenses_by_project(
        db=db,
        project_id=project_id,
        skip=skip,
        limit=limit,
        status_filter=status,
    )


@router.get("/api/projects/{project_id}/expenses/{expense_id}", response_model=ExpenseRead)
def get_project_expense(
    project_id: int,
    expense_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve a single expense scoped to a specific project."""
    return ExpenseService.get_expense(
        db=db,
        project_id=project_id,
        expense_id=expense_id,
    )
