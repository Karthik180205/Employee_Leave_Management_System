from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import (
    authenticate_user,
    clear_session_cookies,
    create_user_session,
    find_valid_session,
    get_current_session,
    get_current_user,
    hash_password,
    require_csrf,
    set_session_cookies,
    verify_password,
)
from backend.config import JWT_EXPIRE_MINUTES, SESSION_COOKIE_NAME
from backend.database import get_db
from backend.models import User, UserSession
from backend.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    SessionResponse,
    UserResponse,
)

router = APIRouter(tags=["authentication"])
DatabaseSession = Annotated[Session, Depends(get_db)]

@router.post("/login", response_model=LoginResponse)
@router.post("/auth/login", response_model=LoginResponse)
def login(
    credentials: LoginRequest,
    request: Request,
    response: Response,
    db: DatabaseSession,
) -> LoginResponse:
    user = authenticate_user(
        db,
        credentials.email.strip().lower(),
        credentials.password,
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    active_session = db.scalar(
        select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.is_active.is_(True),
            UserSession.expires_at > datetime.now(timezone.utc),
        )
    )
    existing_cookie = request.cookies.get(SESSION_COOKIE_NAME)
    if active_session is not None:
        existing_session = (
            find_valid_session(existing_cookie, user, db)
            if existing_cookie
            else None
        )
        if existing_session is not None and existing_session.id == active_session.id:
            set_session_cookies(
                response,
                existing_cookie,
                request.cookies.get("leave_csrf"),
            )
            return LoginResponse(
                expires_in=JWT_EXPIRE_MINUTES * 60,
                user=UserResponse.model_validate(user),
            )

        now = datetime.now(timezone.utc)
        active_session.is_active = False
        active_session.revoked_at = now
        active_session.revoked_by = user.id
        active_session.revocation_reason = "replaced by password login"
        db.commit()

    session_record, token, created = create_user_session(db, user)
    if not created or session_record is None or token is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another sign-in is already in progress. Please try again.",
        )

    set_session_cookies(response, token)
    return LoginResponse(
        expires_in=JWT_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
@router.get("/auth/me", response_model=UserResponse)
def get_me(user: Annotated[User, Depends(get_current_user)]) -> UserResponse:
    return UserResponse.model_validate(user)


@router.get("/auth/session", response_model=SessionResponse)
def get_session(
    user: Annotated[User, Depends(get_current_user)],
    session_record: Annotated[UserSession, Depends(get_current_session)],
) -> SessionResponse:
    expiry = session_record.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return SessionResponse(user=UserResponse.model_validate(user), expires_at=expiry)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    user: Annotated[User, Depends(get_current_user)],
    session_record: Annotated[UserSession, Depends(get_current_session)],
    db: DatabaseSession,
    _csrf: Annotated[None, Depends(require_csrf)],
) -> Response:
    now = datetime.now(timezone.utc)
    session_record.is_active = False
    session_record.revoked_at = now
    session_record.revoked_by = user.id
    session_record.revocation_reason = "user logout"
    db.commit()
    clear_session_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/auth/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    user: Annotated[User, Depends(get_current_user)],
    session_record: Annotated[UserSession, Depends(get_current_session)],
    db: DatabaseSession,
    _csrf: Annotated[None, Depends(require_csrf)],
) -> Response:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current password.",
        )

    now = datetime.now(timezone.utc)
    user.password_hash = hash_password(payload.new_password)
    session_record.is_active = False
    session_record.revoked_at = now
    session_record.revoked_by = user.id
    session_record.revocation_reason = "password changed"
    db.commit()
    clear_session_cookies(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
