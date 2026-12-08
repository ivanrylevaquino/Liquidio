from typing import List
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user, require_roles, client_ip_of, ROLE_ADMIN
from backend.app.models.user import User
from backend.app.schemas.classification import (
    ClassificationRuleCreate,
    ClassificationRuleRead,
    ClassificationRuleUpdate,
    SuggestRequest,
    SuggestionResponse,
)
from backend.app.services.classification_service import ClassificationService

router = APIRouter(tags=["Funding Classification"])


@router.post("/api/classification/suggest", response_model=SuggestionResponse)
def suggest_funding_source(
    body: SuggestRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """UC-3.1: Suggest DOST Reimbursable or CIT-U Counterpart from the rule table, with the rule that produced it."""
    return ClassificationService.suggest(
        db=db,
        project_id=body.project_id,
        line_item_id=body.line_item_id,
        vendor_name=body.vendor_name,
        description=body.description,
        amount=body.amount,
    )


@router.get("/api/classification-rules", response_model=List[ClassificationRuleRead])
def list_rules(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List all classification rules (active and inactive)."""
    return ClassificationService.list_rules(db)


@router.post("/api/classification-rules", response_model=ClassificationRuleRead, status_code=201)
def create_rule(
    rule_in: ClassificationRuleCreate,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Add a funding classification rule (ADMIN). Logged as RULE_CREATED."""
    return ClassificationService.create_rule(db, rule_in, current_user, client_ip_of(request))


@router.put("/api/classification-rules/{rule_id}", response_model=ClassificationRuleRead)
def update_rule(
    rule_id: int,
    rule_in: ClassificationRuleUpdate,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
):
    """Edit or deactivate a rule (ADMIN). Logged as RULE_UPDATED with before/after values."""
    return ClassificationService.update_rule(db, rule_id, rule_in, current_user, client_ip_of(request))
