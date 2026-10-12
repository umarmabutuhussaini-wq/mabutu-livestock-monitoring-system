"""Canonical authentication service logic kept separate from HTTP routes."""

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.database.models import LoginHistory, User
from app.services.email import send_password_reset_otp_email

INVALID_CREDENTIALS = "Invalid username/email or password"


def _now_naive() -> datetime:
    """Return a UTC datetime suitable for legacy MySQL DATETIME columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def authenticate_user(db: Session, identifier: str, password: str) -> User:
    """Authenticate with the legacy active/approved/suspended/lockout rules."""
    settings = get_settings()
    user = db.scalar(
        select(User).where(
            or_(User.username == identifier, User.email == identifier),
            User.is_active.is_(True),
        )
    )
    now = _now_naive()

    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_CREDENTIALS)

    if user.locked_until and user.locked_until > now:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Account is temporarily locked due to excessive failed attempts.",
        )

    if not user.is_approved:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is pending administrator approval")

    if user.is_suspended:
        reason = user.suspension_reason or "Account is suspended"
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=reason)

    if not verify_password(password, user.password_hash):
        user.login_attempts = (user.login_attempts or 0) + 1
        if user.login_attempts >= settings.max_login_attempts:
            user.locked_until = now + timedelta(minutes=settings.lockout_minutes)
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=INVALID_CREDENTIALS)

    user.login_attempts = 0
    user.locked_until = None
    user.last_login = now
    db.commit()
    return user


def login_user(
    db: Session,
    identifier: str,
    password: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
    remember_me: bool = False,
) -> tuple[str, User, int, str | None]:
    """Authenticate and issue a JWT, recording login history and handling remember-me."""
    settings = get_settings()
    user = authenticate_user(db, identifier, password)

    remember_token = None
    if remember_me:
        expires = timedelta(days=30)
        remember_token = secrets.token_hex(32)
        user.remember_token = remember_token
        db.commit()
        db.refresh(user)
    else:
        expires = timedelta(minutes=settings.access_token_expire_minutes)

    token = create_access_token(str(user.id), user.role, expires)
    return token, user, int(expires.total_seconds()), remember_token


def consume_remember_token(
    db: Session,
    remember_token: str,
) -> tuple[str, User, int, str]:
    """Restore authentication using persistent remember token with automatic token rotation."""
    if not remember_token or len(remember_token) < 16:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or malformed remember-me session token",
        )

    user = db.scalar(
        select(User).where(
            User.remember_token == remember_token,
            User.is_active.is_(True),
            User.is_approved.is_(True),
            User.is_suspended.is_(False),
        )
    )
    now = _now_naive()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired persistent session token",
        )

    if user.locked_until and user.locked_until > now:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is temporarily locked due to excessive failed attempts.",
        )

    # Token rotation: invalidate old token immediately and issue a new one
    new_remember_token = secrets.token_hex(32)
    user.remember_token = new_remember_token
    user.last_login = now
    db.commit()
    db.refresh(user)

    expires = timedelta(days=30)
    token = create_access_token(str(user.id), user.role, expires)
    return token, user, int(expires.total_seconds()), new_remember_token


def revoke_remember_token(db: Session, user: User) -> None:
    """Revoke persistent remember token upon logout."""
    user.remember_token = None
    db.commit()


def request_password_reset(db: Session, email: str) -> None:
    """Generate a secure 6-digit OTP, persist it, and dispatch outbound email."""
    user = db.scalar(
        select(User).where(
            User.email == email,
            User.is_active.is_(True),
        )
    )
    if user is None:
        return

    now = _now_naive()
    otp_code = f"{secrets.randbelow(900000) + 100000}"
    reset_token = secrets.token_hex(32)

    user.otp_code = otp_code
    user.otp_expires = now + timedelta(minutes=15)
    user.otp_verified = False
    user.reset_token = reset_token
    user.reset_expires = now + timedelta(hours=1)
    user.login_attempts = 0
    db.commit()

    # Dispatch outbound email (never returns or logs the OTP itself)
    send_password_reset_otp_email(user.email, otp_code)


def verify_password_reset_otp(db: Session, email: str, otp_code: str) -> str:
    """Validate 6-digit OTP code with attempt limiting and lockouts."""
    user = db.scalar(
        select(User).where(
            User.email == email,
            User.is_active.is_(True),
        )
    )
    now = _now_naive()

    if user is None or not user.otp_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid OTP code or email")

    if user.locked_until and user.locked_until > now:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is temporarily locked due to excessive failed attempts.",
        )

    if user.otp_expires and user.otp_expires < now:
        user.otp_code = None
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTP code has expired")

    if user.otp_code != otp_code:
        user.login_attempts = (user.login_attempts or 0) + 1
        if user.login_attempts >= 5:
            user.otp_code = None
            user.otp_expires = None
            user.locked_until = now + timedelta(minutes=15)
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Maximum OTP verification attempts exceeded. Account is temporarily locked.",
            )
        remaining = 5 - user.login_attempts
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid OTP code or email. {remaining} attempts remaining.",
        )

    user.otp_verified = True
    user.login_attempts = 0
    db.commit()
    return user.reset_token or ""


def reset_user_password(db: Session, email: str, reset_token: str, new_password: str) -> None:
    """Reset user password using a verified reset token."""
    user = db.scalar(
        select(User).where(
            User.email == email,
            User.is_active.is_(True),
        )
    )
    now = _now_naive()
    if user is None or not user.reset_token or user.reset_token != reset_token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid reset token or email")
    if user.reset_expires and user.reset_expires < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired")

    user.password_hash = hash_password(new_password)
    user.reset_token = None
    user.reset_expires = None
    user.otp_code = None
    user.otp_expires = None
    user.otp_verified = False
    user.login_attempts = 0
    user.locked_until = None
    db.commit()


def bootstrap_super_admin(db: Session, force_update: bool = False) -> User | None:
    """Bootstrap super_admin account from environment configuration.

    If a super_admin account already exists:
    - Preserves existing credentials; does NOT silently overwrite passwords on startup.
    - Prevents repeated abuse or unexpected resets upon container/service restarts.
    - Dedicated CLI invocation via scripts/bootstrap_admin.py can pass force_update=True.
    """
    settings = get_settings()
    email = settings.super_admin_email.strip()
    raw_pwd = settings.super_admin_password
    if not email or not raw_pwd:
        return None

    user = db.scalar(select(User).where(or_(User.email == email, User.username == "superadmin")))
    if user is None:
        user = User(
            full_name="Super Administrator",
            username="superadmin",
            email=email,
            password_hash=hash_password(raw_pwd),
            role="super_admin",
            is_active=True,
            is_approved=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    elif force_update:
        user.role = "super_admin"
        user.is_active = True
        user.is_approved = True
        user.password_hash = hash_password(raw_pwd)
        db.commit()
        db.refresh(user)

    return user

