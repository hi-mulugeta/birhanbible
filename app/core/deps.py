from typing import Callable
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from jose import JWTError

from app.db.session import get_db
from app.core.security import decode_token
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def _err(status_code: int, am: str, en: str) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"error_am": am, "error_en": en},
    )


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not creds:
        raise _err(
            status.HTTP_401_UNAUTHORIZED, "የመግቢያ ቶከን አስፈለገ", "Authorization required"
        )
    try:
        payload = decode_token(creds.credentials)
        if payload.get("type") != "access":
            raise JWTError("wrong token type")
        user_id = int(payload["sub"])
    except (JWTError, ValueError, KeyError):
        raise _err(status.HTTP_401_UNAUTHORIZED, "የተሳሳተ ቶከን", "Invalid token")

    user = db.get(User, user_id)
    if not user:
        raise _err(status.HTTP_401_UNAUTHORIZED, "ተጠቃሚው አልተገኘም", "User not found")
    return user


def require_role(*roles: str) -> Callable:
    """
    Dependency factory. Usage:
        @router.post(..., dependencies=[Depends(require_role("admin"))])
    """
    allowed = set(roles)

    def _checker(current: User = Depends(get_current_user)) -> User:
        if current.role not in allowed:
            raise _err(
                status.HTTP_403_FORBIDDEN,
                "ይህን ለማድረግ ፈቃድ የለዎትም",
                f"Requires one of roles: {sorted(allowed)}",
            )
        return current

    return _checker


# Convenience shortcuts
require_admin = require_role("admin")
require_contributor = require_role("contributor", "admin")
