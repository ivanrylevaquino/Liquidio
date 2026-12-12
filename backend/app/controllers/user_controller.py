from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from typing import List

from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user, require_roles, client_ip_of, ROLE_ADMIN, ROLE_APPROVER
from backend.app.schemas.user import UserCreate, UserRead, UserRoleUpdate
from backend.app.services.user_service import UserService
from backend.app.models.user import User

router = APIRouter(prefix="/api/users", tags=["Users"])


@router.post("", response_model=UserRead, status_code=201)
def create_user(
    user_in: UserCreate,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db)
):
    """
    Create a new user account with a role (ADMIN only, REQ-402/404).
    Minimum password length 8 characters. Passwords never returned or logged.
    """
    return UserService.create_user(
        db=db,
        user_in=user_in,
        acting_user=current_user,
        client_ip=client_ip_of(request)
    )


@router.get("", response_model=List[UserRead])
def list_users(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_APPROVER)),
    db: Session = Depends(get_db)
):
    """List registered users (admin screens and the approver's activity-log filter)."""
    return UserService.list_users(db, skip=skip, limit=limit)


@router.put("/{user_id}/role", response_model=UserRead)
def change_user_role(
    user_id: int,
    role_in: UserRoleUpdate,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db)
):
    """Assign ENCODER, APPROVER or ADMIN to a user (ADMIN only). Logged as USER_ROLE_CHANGED."""
    return UserService.change_role(
        db=db,
        target_user_id=user_id,
        new_role=role_in.role,
        acting_user=current_user,
        client_ip=client_ip_of(request)
    )


@router.post("/{user_id}/deactivate", response_model=UserRead)
def deactivate_user(
    user_id: int,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db)
):
    """
    Deactivate a user account (ADMIN only).
    Guards: cannot deactivate yourself, the last active user or the last active admin.
    """
    return UserService.deactivate_user(
        db=db,
        target_user_id=user_id,
        acting_user=current_user,
        client_ip=client_ip_of(request)
    )
