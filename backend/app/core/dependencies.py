from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
import jwt

from backend.app.core.database import get_db
from backend.app.core.security import decode_access_token
from backend.app.repositories.user_repository import UserRepository
from backend.app.models.user import User

# HTTP Bearer scheme for JWT authentication in header: Authorization: Bearer <token>
security_bearer = HTTPBearer(auto_error=True)

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security_bearer),
    db: Session = Depends(get_db)
) -> User:
    """
    FastAPI dependency that extracts and validates the JWT Bearer token,
    and returns the authenticated active User domain entity.
    Protected endpoints require only an authenticated, active user.
    """
    token = credentials.credentials
    try:
        payload = decode_access_token(token)
        user_id_str: str = payload.get("sub")
        if user_id_str is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token claims: subject missing",
                headers={"WWW-Authenticate": "Bearer"},
            )
        user_id = int(user_id_str)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = UserRepository.get_by_id(db, user_id=user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated"
        )
    return user


# ------------------------------------------------------------------------------
# Role-based access control (REQ-402)
# ------------------------------------------------------------------------------
ROLE_ENCODER = "ENCODER"
ROLE_APPROVER = "APPROVER"
ROLE_ADMIN = "ADMIN"
ALL_ROLES = (ROLE_ENCODER, ROLE_APPROVER, ROLE_ADMIN)


def require_roles(*allowed_roles: str):
    """
    Dependency factory: allows the request only if the authenticated user's role
    is one of allowed_roles. Usage: Depends(require_roles(ROLE_ADMIN)).
    """
    allowed = set(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Your role ({current_user.role}) is not allowed to perform this action."
            )
        return current_user

    return _checker


def client_ip_of(request) -> str | None:
    """Return the caller's IP address for audit logging."""
    return request.client.host if request.client else None
