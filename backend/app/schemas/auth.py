"""Pydantic schemas for authentication and authorization endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    """User login request payload."""

    model_config = ConfigDict(extra="forbid")

    identifier: str = Field(min_length=1, description="Username or email address")
    password: str = Field(min_length=1, description="Raw password string")
    remember_me: bool = Field(default=False, description="Persist session for extended duration")


class TokenResponse(BaseModel):
    """JWT bearer access token response."""

    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    remember_token: str | None = None


class AuthenticatedUserResponse(BaseModel):
    """Safe user profile response excluding secret fields."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    full_name: str | None = None
    role: str
    farm_id: int | None = None
    phone_number: str | None = None
    avatar: str | None = None
    is_active: bool = True
    is_approved: bool = False
    is_suspended: bool = False
    last_login: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PermissionResponse(BaseModel):
    """Role permission matrix entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int | None = None
    role: str
    module: str
    can_view: bool = False
    can_create: bool = False
    can_edit: bool = False
    can_delete: bool = False


class PermissionUpdateItem(BaseModel):
    """Role permission item to update or create."""

    model_config = ConfigDict(extra="forbid")

    role: str = Field(description="Canonical role name")
    module: str = Field(min_length=1, max_length=60, description="Module identifier")
    can_view: bool = False
    can_create: bool = False
    can_edit: bool = False
    can_delete: bool = False


class UpdatePermissionsRequest(BaseModel):
    """Batch permissions update payload."""

    model_config = ConfigDict(extra="forbid")

    permissions: list[PermissionUpdateItem] = Field(min_length=1, description="List of permission updates")


class ForgotPasswordRequest(BaseModel):
    """Self-service password reset request payload."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=160, description="Registered email address")


class ForgotPasswordResponse(BaseModel):
    """Response returned upon password reset request."""

    message: str
    email: str


class VerifyOtpRequest(BaseModel):
    """OTP code verification request."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=160)
    otp_code: str = Field(min_length=4, max_length=10, description="Received 6-digit OTP code")


class VerifyOtpResponse(BaseModel):
    """Response on successful OTP verification."""

    verified: bool
    reset_token: str
    message: str


class ResetPasswordRequest(BaseModel):
    """Payload to reset password using token."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=160)
    reset_token: str = Field(min_length=10, max_length=128, description="Verified reset token")
    new_password: str = Field(min_length=8, max_length=128, description="New strong password")
    confirm_password: str | None = Field(default=None, max_length=128, description="Password confirmation")


class RememberLoginRequest(BaseModel):
    """Payload to restore an active session using persistent remember-me token."""

    model_config = ConfigDict(extra="forbid")

    remember_token: str = Field(min_length=16, max_length=128, description="Persistent remember token")


class LogoutResponse(BaseModel):
    """Response returned upon successful logout and session revocation."""

    message: str


class MessageResponse(BaseModel):
    """Generic status message response."""

    message: str


class CreateUserRequest(BaseModel):
    """Payload to create a new user account (Super Admin only)."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=120)
    username: str = Field(min_length=3, max_length=60)
    email: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="farm_worker")
    farm_id: int | None = None


class UpdateUserStatusRequest(BaseModel):
    """Payload to update an existing user's status or role (Super Admin only)."""

    model_config = ConfigDict(extra="forbid")

    is_active: bool | None = None
    is_approved: bool | None = None
    role: str | None = None
    farm_id: int | None = None


class ActivityLogResponse(BaseModel):
    """Audit log entry representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None = None
    action: str
    entity_type: str | None = None
    entity_id: int | None = None
    ip_address: str | None = None
    created_at: datetime


class SystemStatusResponse(BaseModel):
    """Comprehensive system and model readiness status (Super Admin only)."""

    status: str
    app_version: str
    database_connected: bool
    health_risk_model_version: str
    health_risk_model_verified: bool
    total_users: int
    active_users: int
    total_animals: int


