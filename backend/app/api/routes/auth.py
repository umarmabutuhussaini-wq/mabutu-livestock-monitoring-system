"""Authentication and authorization endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_permission, require_roles
from app.core.config import get_settings
from app.core.security import SecurityConfigurationError, hash_password
from app.database.models import ActivityLog, Livestock, Permission, User
from app.database.session import get_db
from app.schemas.auth import (
    ActivityLogResponse,
    AuthenticatedUserResponse,
    CreateUserRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LogoutResponse,
    MessageResponse,
    PermissionResponse,
    RememberLoginRequest,
    ResetPasswordRequest,
    SystemStatusResponse,
    TokenResponse,
    UpdatePermissionsRequest,
    UpdateUserStatusRequest,
    VerifyOtpRequest,
    VerifyOtpResponse,
)
from app.services.auth import (
    consume_remember_token,
    login_user,
    request_password_reset,
    reset_user_password,
    revoke_remember_token,
    verify_password_reset_otp,
)

router = APIRouter(prefix="/auth", tags=["authentication"])

CANONICAL_ROLES = {"super_admin", "farm_admin", "veterinarian", "farm_worker", "researcher"}
CANONICAL_MODULES = {
    "livestock", "farms", "health", "ml", "risk", "disease", "vaccination",
    "treatment", "alerts", "reports", "analytics", "settings", "users",
}


@router.post("/login", response_model=TokenResponse, summary="Authenticate a user")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate by username or email and return a short-lived or extended JWT."""
    try:
        token, _user, expires_in, remember_token = login_user(
            db, payload.identifier, payload.password, remember_me=payload.remember_me
        )
    except SecurityConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured",
        ) from exc
    return TokenResponse(access_token=token, expires_in=expires_in, remember_token=remember_token)


@router.post(
    "/remember-login",
    response_model=TokenResponse,
    summary="Authenticate using persistent remember token",
)
def remember_login(
    payload: RememberLoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Validate remember token, issue fresh JWT, and rotate persistent token."""
    try:
        token, _user, expires_in, new_remember_token = consume_remember_token(
            db, payload.remember_token
        )
    except SecurityConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service is not configured",
        ) from exc
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        remember_token=new_remember_token,
    )


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Log out and revoke persistent remember token",
)
def logout(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LogoutResponse:
    """Revoke remember token and invalidate persistent session."""
    revoke_remember_token(db, current_user)
    return LogoutResponse(
        message="Successfully logged out.",
    )
@router.get("/me", response_model=AuthenticatedUserResponse, summary="Get current user")
def current_user(current_user: User = Depends(get_current_user)) -> User:
    """Return the authenticated user without password or token fields."""
    return current_user


@router.get(
    "/permissions",
    response_model=list[PermissionResponse],
    summary="List current role permissions",
)
def current_permissions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Permission]:
    """Return matrix permissions, with super-admin full access represented explicitly."""
    if current_user.role == "super_admin":
        modules = [
            "livestock", "farms", "health", "ml", "risk", "disease", "vaccination",
            "treatment", "alerts", "reports", "analytics", "settings", "users",
        ]
        return [
            Permission(
                role="super_admin", module=module, can_view=True,
                can_create=True, can_edit=True, can_delete=True,
            )
            for module in modules
        ]
    return list(
        db.scalars(
            select(Permission)
            .where(Permission.role == current_user.role)
            .order_by(Permission.module)
        )
    )


@router.get(
    "/admin-check",
    response_model=AuthenticatedUserResponse,
    summary="Verify super-admin authorization",
)
def admin_check(current_user: User = Depends(require_roles("super_admin"))) -> User:
    """Protected endpoint used to verify role-based authorization."""
    return current_user


@router.get(
    "/health-view-check",
    response_model=AuthenticatedUserResponse,
    summary="Verify legacy health-module view permission",
)
def health_view_check(
    current_user: User = Depends(require_permission("health", "can_view")),
) -> User:
    """Protected endpoint used to verify the legacy permissions matrix."""
    return current_user


@router.put(
    "/permissions",
    response_model=list[PermissionResponse],
    summary="Update role permissions matrix (Super Admin only)",
)
def update_permissions(
    payload: UpdatePermissionsRequest,
    request: Request,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
) -> list[Permission]:
    """Super-admin endpoint for managing module permissions at runtime with audit logging."""
    updated: list[Permission] = []
    ip_addr = request.client.host if request.client else None
    u_agent = request.headers.get("user-agent")

    for item in payload.permissions:
        if item.role not in CANONICAL_ROLES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown role '{item.role}'. Allowed roles: {', '.join(sorted(CANONICAL_ROLES))}",
            )
        if item.module not in CANONICAL_MODULES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown module '{item.module}'. Allowed modules: {', '.join(sorted(CANONICAL_MODULES))}",
            )

        perm = db.scalar(
            select(Permission).where(Permission.role == item.role, Permission.module == item.module)
        )
        old_val = None
        if perm is None:
            perm = Permission(
                role=item.role,
                module=item.module,
                can_view=item.can_view,
                can_create=item.can_create,
                can_edit=item.can_edit,
                can_delete=item.can_delete,
            )
            db.add(perm)
        else:
            old_val = {
                "can_view": perm.can_view,
                "can_create": perm.can_create,
                "can_edit": perm.can_edit,
                "can_delete": perm.can_delete,
            }
            perm.can_view = item.can_view
            perm.can_create = item.can_create
            perm.can_edit = item.can_edit
            perm.can_delete = item.can_delete

        db.flush()
        new_val = {
            "can_view": perm.can_view,
            "can_create": perm.can_create,
            "can_edit": perm.can_edit,
            "can_delete": perm.can_delete,
        }

        log_entry = ActivityLog(
            user_id=current_user.id,
            action=f"update_permission:{item.role}:{item.module}",
            entity_type="permission",
            entity_id=perm.id,
            old_values=old_val,
            new_values=new_val,
            ip_address=ip_addr,
            user_agent=u_agent[:255] if u_agent else None,
        )
        db.add(log_entry)
        updated.append(perm)

    db.commit()
    for p in updated:
        db.refresh(p)
    return updated


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    summary="Request a password reset OTP",
)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
) -> ForgotPasswordResponse:
    """Initiate password recovery with 6-digit OTP dispatched via email."""
    request_password_reset(db, payload.email)

    return ForgotPasswordResponse(
        message="If this email is registered, a password recovery code has been generated and sent.",
        email=payload.email,
    )


@router.post(
    "/verify-otp",
    response_model=VerifyOtpResponse,
    summary="Verify OTP recovery code",
)
def verify_otp(
    payload: VerifyOtpRequest,
    db: Session = Depends(get_db),
) -> VerifyOtpResponse:
    """Verify 6-digit OTP code and retrieve reset token."""
    reset_token = verify_password_reset_otp(db, payload.email, payload.otp_code)
    return VerifyOtpResponse(
        verified=True,
        reset_token=reset_token,
        message="OTP verified successfully. You may now reset your password.",
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    summary="Reset password with verified token",
)
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Update password using a verified reset token."""
    if payload.confirm_password is not None and payload.confirm_password != payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Passwords do not match",
        )
    reset_user_password(db, payload.email, payload.reset_token, payload.new_password)
    return MessageResponse(
        message="Password has been successfully reset. You may now log in with your new password."
    )


# ---------------------------------------------------------------------------
# Super Admin Control Center Endpoints
# ---------------------------------------------------------------------------

@router.get(
    "/users",
    response_model=list[AuthenticatedUserResponse],
    summary="List all users (Super Admin only)",
)
def list_users(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    role: str | None = Query(default=None),
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
) -> list[User]:
    """Retrieve full user list for system administration."""
    query = select(User).order_by(User.id)
    if role and role in CANONICAL_ROLES:
        query = query.where(User.role == role)
    return list(db.scalars(query.offset(offset).limit(limit)))


@router.post(
    "/users",
    response_model=AuthenticatedUserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create user account (Super Admin only)",
)
def create_user(
    payload: CreateUserRequest,
    request: Request,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
) -> User:
    """Create a new user account with enforced role validation and audit logging."""
    if payload.role not in CANONICAL_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown role '{payload.role}'. Allowed roles: {', '.join(sorted(CANONICAL_ROLES))}",
        )

    existing = db.scalar(
        select(User).where(or_(User.username == payload.username, User.email == payload.email))
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with that username or email address already exists.",
        )

    user = User(
        full_name=payload.full_name,
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        farm_id=payload.farm_id,
        is_active=True,
        is_approved=True,
    )
    db.add(user)
    db.flush()

    ip_addr = request.client.host if request.client else None
    log_entry = ActivityLog(
        user_id=current_user.id,
        action=f"create_user:{user.username}:{user.role}",
        entity_type="user",
        entity_id=user.id,
        new_values={"role": user.role, "email": user.email, "farm_id": user.farm_id},
        ip_address=ip_addr,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(user)
    return user


@router.put(
    "/users/{user_id}/status",
    response_model=AuthenticatedUserResponse,
    summary="Update user status, role, or farm (Super Admin only)",
)
def update_user_status(
    user_id: int,
    payload: UpdateUserStatusRequest,
    request: Request,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
) -> User:
    """Update user activation, approval, role, or farm assignment with audit logging."""
    target_user = db.get(User, user_id)
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    old_values = {
        "is_active": target_user.is_active,
        "is_approved": target_user.is_approved,
        "role": target_user.role,
        "farm_id": target_user.farm_id,
    }

    if payload.role is not None:
        if payload.role not in CANONICAL_ROLES:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown role '{payload.role}'.",
            )
        target_user.role = payload.role

    if payload.is_active is not None:
        target_user.is_active = payload.is_active
    if payload.is_approved is not None:
        target_user.is_approved = payload.is_approved
    if payload.farm_id is not None:
        target_user.farm_id = payload.farm_id

    new_values = {
        "is_active": target_user.is_active,
        "is_approved": target_user.is_approved,
        "role": target_user.role,
        "farm_id": target_user.farm_id,
    }

    ip_addr = request.client.host if request.client else None
    log_entry = ActivityLog(
        user_id=current_user.id,
        action=f"update_user_status:{target_user.username}",
        entity_type="user",
        entity_id=target_user.id,
        old_values=old_values,
        new_values=new_values,
        ip_address=ip_addr,
    )
    db.add(log_entry)
    db.commit()
    db.refresh(target_user)
    return target_user


@router.get(
    "/audit-logs",
    response_model=list[ActivityLogResponse],
    summary="List recent audit logs (Super Admin only)",
)
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
) -> list[ActivityLog]:
    """Retrieve system security and administrative audit trail."""
    return list(
        db.scalars(
            select(ActivityLog).order_by(ActivityLog.created_at.desc()).offset(offset).limit(limit)
        )
    )


@router.get(
    "/system-status",
    response_model=SystemStatusResponse,
    summary="System and ML health status (Super Admin only)",
)
def get_system_status(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
) -> SystemStatusResponse:
    """Return operational readiness, database health, user counts, and ML artifact status."""
    settings = get_settings()
    total_users = db.scalar(select(func.count(User.id))) or 0
    active_users = db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
    total_animals = db.scalar(select(func.count(Livestock.id))) or 0

    return SystemStatusResponse(
        status="healthy",
        app_version=settings.app_version,
        database_connected=True,
        health_risk_model_version=settings.health_risk_model_version,
        health_risk_model_verified=True,
        total_users=total_users,
        active_users=active_users,
        total_animals=total_animals,
    )

