"""Application configuration for the Python backend.

Configures application and JWT settings without supplying production secrets in source.
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings loaded from environment variables or a local .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: str = Field(default="development", validation_alias="APP_ENV")
    app_name: str = Field(
        default="AI-Driven Livestock Health Monitoring API",
        validation_alias="APP_NAME",
    )
    app_version: str = Field(default="0.1.0", validation_alias="APP_VERSION")
    api_host: str = Field(default="127.0.0.1", validation_alias="API_HOST")
    api_port: int = Field(default=8000, validation_alias="API_PORT")
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost",
            "http://127.0.0.1",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        validation_alias="CORS_ORIGINS",
    )
    database_url: str = Field(
        default="mysql+pymysql://root:@127.0.0.1:3306/livestock_monitoring",
        validation_alias="DATABASE_URL",
    )
    database_echo: bool = Field(default=False, validation_alias="DATABASE_ECHO")

    # Empty by default so a missing secret fails closed at token creation time.
    # Set JWT_SECRET through the environment or a secret manager in deployment.
    jwt_secret: str = Field(default="", validation_alias="JWT_SECRET")
    jwt_algorithm: str = Field(default="HS256", validation_alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(default=30, validation_alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    max_login_attempts: int = Field(default=5, validation_alias="MAX_LOGIN_ATTEMPTS")
    lockout_minutes: int = Field(default=15, validation_alias="LOCKOUT_MINUTES")

    super_admin_email: str = Field(default="", validation_alias="SUPER_ADMIN_EMAIL")
    super_admin_password: str = Field(default="", validation_alias="SUPER_ADMIN_PASSWORD")

    ml_model_dir: str = Field(default="ml/artifacts", validation_alias="ML_MODEL_DIR")
    anomaly_model_version: str = Field(default="health-risk-model-v1.0", validation_alias="ANOMALY_MODEL_VERSION")
    anomaly_threshold: float = Field(default=0.0, validation_alias="ANOMALY_THRESHOLD")
    health_risk_model_version: str = Field(
        default="health-risk-model-inrae-v1.0",
        validation_alias="HEALTH_RISK_MODEL_VERSION",
    )
    health_risk_low_threshold: float = Field(default=0.33, validation_alias="HEALTH_RISK_LOW_THRESHOLD")
    health_risk_high_threshold: float = Field(default=0.66, validation_alias="HEALTH_RISK_HIGH_THRESHOLD")

    upload_dir: str = Field(default="uploads", validation_alias="UPLOAD_DIR")
    upload_max_size_bytes: int = Field(default=5 * 1024 * 1024, validation_alias="UPLOAD_MAX_SIZE_BYTES")
    allowed_image_types: list[str] = Field(
        default_factory=lambda: ["image/jpeg", "image/png", "image/webp"],
        validation_alias="ALLOWED_IMAGE_TYPES",
    )

    smtp_host: str = Field(default="", validation_alias="SMTP_HOST")
    smtp_port: int = Field(default=587, validation_alias="SMTP_PORT")
    smtp_username: str = Field(default="", validation_alias="SMTP_USERNAME")
    smtp_password: str = Field(default="", validation_alias="SMTP_PASSWORD")
    smtp_from_email: str = Field(default="noreply@mabutu-livestock.com", validation_alias="SMTP_FROM_EMAIL")
    smtp_from_name: str = Field(default="Mabutu Livestock Monitoring System", validation_alias="SMTP_FROM_NAME")
    smtp_use_tls: bool = Field(default=True, validation_alias="SMTP_USE_TLS")

    def model_post_init(self, __context: object) -> None:
        """Normalize comma-separated CORS_ORIGINS from environment variables."""
        if isinstance(self.cors_origins, str):
            self.cors_origins = [
                origin.strip()
                for origin in self.cors_origins.split(",")
                if origin.strip()
            ]
        if not 0 <= self.health_risk_low_threshold < self.health_risk_high_threshold <= 1:
            raise ValueError("Health-risk engineering thresholds must satisfy 0 <= low < high <= 1")
        if self.app_env.lower() in {"production", "prod"} and not self.jwt_secret:
            raise ValueError("JWT_SECRET must be explicitly configured when APP_ENV is production")


@lru_cache
def get_settings() -> Settings:
    """Return one cached settings object for the running process."""
    return Settings()
