from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import UserRegister, UserLogin, UserOut, TokenOut
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
)
from app.core.deps import get_current_user

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post(
    "/register", response_model=TokenOut, status_code=201, summary="Register a new user"
)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    """
    Create an account and immediately receive access + refresh tokens.

    New users start with the `reader` role. To grant elevated permissions,
    an admin runs `python -m scripts.make_admin <email> <role>`.
    """

    if db.query(User).filter_by(email=payload.email).first():
        raise HTTPException(
            409,
            detail={"error_am": "ኢሜይሉ ተመዝግቧል", "error_en": "Email already registered"},
        )
    if db.query(User).filter_by(username=payload.username).first():
        raise HTTPException(
            409,
            detail={"error_am": "የተጠቃሚ ስሙ ተይዟል", "error_en": "Username already taken"},
        )

    user = User(
        email=payload.email,
        username=payload.username,
        display_name_am=payload.display_name_am or payload.username,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "user": user,
        "access_token": create_access_token(user.id),
        "refresh_token": create_refresh_token(user.id),
    }


@router.post("/login", response_model=TokenOut)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            401, detail={"error_am": "የተሳሳተ መረጃ", "error_en": "Invalid credentials"}
        )
    return {
        "user": user,
        "access_token": create_access_token(user.id),
        "refresh_token": create_refresh_token(user.id),
    }


@router.post("/refresh")
def refresh(refresh_token: str, db: Session = Depends(get_db)):
    from jose import JWTError
    from app.core.security import decode_token

    try:
        payload = decode_token(refresh_token)
        if payload.get("type") != "refresh":
            raise JWTError("wrong type")
        user_id = int(payload["sub"])
    except (JWTError, ValueError, KeyError):
        raise HTTPException(
            401, detail={"error_am": "የተሳሳተ ቶከን", "error_en": "Invalid refresh token"}
        )
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(401, detail="User not found")
    return {"access_token": create_access_token(user.id)}


@router.get("/me", response_model=UserOut)
def me(current: User = Depends(get_current_user)):
    return current
