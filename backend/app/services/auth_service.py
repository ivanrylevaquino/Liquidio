import threading
import time
from typing import Dict, List, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from backend.app.repositories.user_repository import UserRepository
from backend.app.repositories.activity_log_repository import ActivityLogRepository
from backend.app.core.security import verify_password, create_access_token
from backend.app.schemas.auth import TokenResponse
from backend.app.schemas.user import UserRead

# Brute-force protection (REQ-407): after MAX_FAILED_LOGINS failures for the same
# username from the same IP within LOCKOUT_WINDOW seconds, further attempts are refused
# until the window passes. In memory: the hosted deployment runs a single instance.
MAX_FAILED_LOGINS = 5
LOCKOUT_WINDOW = 15 * 60
_failed_logins: Dict[Tuple[str, str], List[float]] = {}
_failed_lock = threading.Lock()


def _attempt_key(username: str, ip_address: str | None) -> Tuple[str, str]:
    return (username.strip().lower(), ip_address or "")


def _recent_failures(key: Tuple[str, str]) -> List[float]:
    now = time.monotonic()
    with _failed_lock:
        recent = [t for t in _failed_logins.get(key, []) if now - t < LOCKOUT_WINDOW]
        _failed_logins[key] = recent
        return recent


def _record_failure(key: Tuple[str, str]) -> None:
    with _failed_lock:
        _failed_logins.setdefault(key, []).append(time.monotonic())


def reset_login_throttle() -> None:
    with _failed_lock:
        _failed_logins.clear()


class AuthService:
    """
    Business service encapsulating authentication, session token issuance,
    and audit logging for all authentication events.
    """
    @staticmethod
    def authenticate(
        db: Session,
        username: str,
        password: str,
        ip_address: str | None = None
    ) -> TokenResponse:
        key = _attempt_key(username, ip_address)
        recent = _recent_failures(key)
        if len(recent) >= MAX_FAILED_LOGINS:
            retry_after = int(LOCKOUT_WINDOW - (time.monotonic() - recent[0])) + 1
            ActivityLogRepository.insert(
                db=db,
                action_type="LOGIN_LOCKED",
                entity_name="users",
                entity_id=None,
                user_id=None,
                details={"attempted_username": username, "retry_after_seconds": retry_after},
                ip_address=ip_address
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed sign-in attempts. Try again in {max(1, retry_after // 60)} minute(s).",
                headers={"Retry-After": str(retry_after)},
            )

        user = UserRepository.get_by_username(db, username=username)

        # 1. Unrecognized username
        if not user:
            ActivityLogRepository.insert(
                db=db,
                action_type="LOGIN_FAILED",
                entity_name="users",
                entity_id=None,
                user_id=None,
                details={"attempted_username": username, "reason": "User not found"},
                ip_address=ip_address
            )
            _record_failure(key)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # 2. Deactivated account
        if not user.is_active:
            ActivityLogRepository.insert(
                db=db,
                action_type="LOGIN_FAILED",
                entity_name="users",
                entity_id=user.id,
                user_id=user.id,
                details={"username": user.username, "reason": "Account deactivated"},
                ip_address=ip_address
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is deactivated"
            )

        # 3. Invalid password
        if not verify_password(password, user.password_hash):
            ActivityLogRepository.insert(
                db=db,
                action_type="LOGIN_FAILED",
                entity_name="users",
                entity_id=user.id,
                user_id=user.id,
                details={"username": user.username, "reason": "Invalid credentials"},
                ip_address=ip_address
            )
            _record_failure(key)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # 4. Successful authentication
        with _failed_lock:
            _failed_logins.pop(key, None)
        ActivityLogRepository.insert(
            db=db,
            action_type="LOGIN_SUCCESS",
            entity_name="users",
            entity_id=user.id,
            user_id=user.id,
            details={"username": user.username, "role": user.role},
            ip_address=ip_address
        )

        token_data = {
            "sub": str(user.id),
            "username": user.username,
            "role": user.role
        }
        access_token = create_access_token(data=token_data)

        return TokenResponse(
            access_token=access_token,
            token_type="bearer",
            user=UserRead.model_validate(user)
        )
