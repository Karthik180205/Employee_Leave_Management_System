import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated, Callable
from uuid import uuid4

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import (
    CSRF_COOKIE_NAME,
    JWT_ALGORITHM,
    JWT_EXPIRE_MINUTES,
    JWT_SECRET,
    SESSION_COOKIE_NAME,
    SESSION_COOKIE_SECURE,
)
from backend.database import get_db
from backend.models import User, UserRole, UserSession

password_hasher = PasswordHash.recommended()
_unused_bearer_scheme = HTTPBearer(auto_error=False)
_dummy_password_hash = password_hasher.hash("not-a-real-account-password")


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def create_access_token(
    user: User,
    session_id: str,
    jwt_id: str,
    now: datetime | None = None,
) -> str:
    issued_at = now or datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "sid": session_id,
        "jti": jwt_id,
        "iat": issued_at,
        "exp": issued_at + timedelta(minutes=JWT_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication is required.",
    )


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        JWT_SECRET,
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "role", "sid", "jti", "iat", "exp"]},
    )


def find_valid_session(
    token: str,
    user: User,
    db: Session,
    now: datetime | None = None,
) -> UserSession | None:
    try:
        payload = decode_access_token(token)
        if int(payload["sub"]) != user.id or payload["role"] != user.role:
            return None
        session_record = db.get(UserSession, payload["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        return None

    current_time = now or datetime.now(timezone.utc)
    if (
        session_record is None
        or session_record.user_id != user.id
        or session_record.jwt_id != payload["jti"]
        or not session_record.is_active
        or session_record.expires_at.replace(tzinfo=timezone.utc) <= current_time
        or not user.is_active
    ):
        return None
    return session_record


def get_current_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> User:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise _unauthorized()
    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])
        session_record = db.get(UserSession, payload["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise _unauthorized() from None

    user = db.get(User, user_id)
    now = datetime.now(timezone.utc)
    if (
        user is None
        or not user.is_active
        or user.role != payload["role"]
        or session_record is None
        or session_record.user_id != user.id
        or session_record.jwt_id != payload["jti"]
        or not session_record.is_active
    ):
        raise _unauthorized()

    expires_at = session_record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        session_record.is_active = False
        session_record.revoked_at = now
        session_record.revocation_reason = "expired"
        db.commit()
        raise _unauthorized()

    session_record.last_activity_at = now
    request.state.auth_session = session_record
    db.commit()
    return user


def get_current_session(request: Request) -> UserSession:
    session_record = getattr(request.state, "auth_session", None)
    if session_record is None:
        raise _unauthorized()
    return session_record


def require_csrf(request: Request) -> None:
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME, "")
    header_token = request.headers.get("X-CSRF-Token", "")
    if not cookie_token or not header_token or not hmac.compare_digest(
        cookie_token,
        header_token,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The CSRF token is missing or invalid. Refresh and try again.",
        )


def set_session_cookies(response, token: str, csrf_token: str | None = None) -> str:
    csrf_value = csrf_token or secrets.token_urlsafe(32)
    max_age = JWT_EXPIRE_MINUTES * 60
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        max_age=max_age,
        httponly=True,
        secure=SESSION_COOKIE_SECURE,
        samesite="strict",
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE_NAME,
        csrf_value,
        max_age=max_age,
        httponly=False,
        secure=SESSION_COOKIE_SECURE,
        samesite="strict",
        path="/",
    )
    return csrf_value


def clear_session_cookies(response) -> None:
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        httponly=True,
        secure=SESSION_COOKIE_SECURE,
        samesite="strict",
        path="/",
    )
    response.delete_cookie(
        CSRF_COOKIE_NAME,
        httponly=False,
        secure=SESSION_COOKIE_SECURE,
        samesite="strict",
        path="/",
    )


def authenticate_user(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email))
    password_hash = user.password_hash if user is not None else _dummy_password_hash
    password_matches = verify_password(password, password_hash)
    if user is None or not user.is_active or not password_matches:
        return None
    return user


def create_user_session(
    db: Session,
    user: User,
    now: datetime | None = None,
) -> tuple[UserSession | None, str | None, bool]:
    current_time = now or datetime.now(timezone.utc)
    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.is_active.is_(True),
            UserSession.expires_at <= current_time,
        )
        .values(
            is_active=False,
            revoked_at=current_time,
            revocation_reason="expired",
        )
    )
    db.commit()

    active_session = db.scalar(
        select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.is_active.is_(True),
        )
    )
    if active_session is not None:
        return None, None, False

    session_id = uuid4().hex
    jwt_id = uuid4().hex
    expiry = current_time + timedelta(minutes=JWT_EXPIRE_MINUTES)
    session_record = UserSession(
        id=session_id,
        user_id=user.id,
        jwt_id=jwt_id,
        created_at=current_time,
        expires_at=expiry,
        last_activity_at=current_time,
        is_active=True,
    )
    db.add(session_record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None, None, False
    return session_record, create_access_token(user, session_id, jwt_id, current_time), True


def require_role(required_role: UserRole) -> Callable:
    def role_dependency(user: Annotated[User, Depends(get_current_user)]) -> User:
        if user.role != required_role.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not permitted to perform this action.",
            )
        return user

    return role_dependency
