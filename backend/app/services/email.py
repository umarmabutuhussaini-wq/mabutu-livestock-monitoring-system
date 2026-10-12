"""Email delivery service with SMTP support and testable transport abstraction."""

import logging
import smtplib
from dataclasses import dataclass
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Callable

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class DeliveredEmail:
    """Structure representing a dispatched email message."""

    recipient: str
    subject: str
    body_text: str
    body_html: str | None = None


# Optional hook for unit/integration tests to observe outbound delivery without a live SMTP server
_TEST_TRANSPORT: Callable[[DeliveredEmail], None] | None = None


def set_email_transport(transport: Callable[[DeliveredEmail], None] | None) -> None:
    """Set a test transport hook for verifying outbound messages."""
    global _TEST_TRANSPORT
    _TEST_TRANSPORT = transport


def reset_email_transport() -> None:
    """Reset the test transport hook."""
    global _TEST_TRANSPORT
    _TEST_TRANSPORT = None



def send_password_reset_otp_email(to_email: str, otp_code: str) -> bool:
    """Construct and dispatch an email with the password reset OTP code.

    Returns True if the message was dispatched or captured by a test transport.
    If SMTP_HOST is not configured, logs a clear structured warning and safely suppresses delivery.
    """
    settings = get_settings()
    subject = "Mabutu Livestock Monitoring System - Password Reset Verification Code"
    sender = f"{settings.smtp_from_name} <{settings.smtp_from_email}>"

    text_content = (
        "Hello,\n\n"
        "A password reset was requested for your Mabutu Livestock Monitoring System account.\n\n"
        f"Your verification code is: {otp_code}\n\n"
        "This code will expire in 15 minutes. If you did not make this request, "
        "you can safely ignore this email.\n\n"
        "— Mabutu Livestock Monitoring System"
    )

    html_content = (
        "<!DOCTYPE html><html><body>"
        "<div style='font-family: sans-serif; max-width: 520px; padding: 20px; border: 1px solid #e2e8f0; border-radius: 8px;'>"
        "<h2 style='color: #0f766e;'>Mabutu Livestock Monitoring System</h2>"
        "<p>A password reset was requested for your account.</p>"
        "<p>Your 6-digit verification code is:</p>"
        f"<div style='font-size: 24px; font-weight: bold; letter-spacing: 4px; padding: 12px; background: #f0fdfa; color: #0d9488; text-align: center; border-radius: 6px;'>{otp_code}</div>"
        "<p style='color: #64748b; font-size: 13px; margin-top: 16px;'>This code is valid for 15 minutes. If you did not request a password reset, please disregard this email.</p>"
        "</div></body></html>"
    )

    # 1. Test transport hook (used by automated tests)
    if _TEST_TRANSPORT is not None:
        try:
            delivered = DeliveredEmail(
                recipient=to_email,
                subject=subject,
                body_text=text_content,
                body_html=html_content,
            )
            _TEST_TRANSPORT(delivered)
            logger.info("Password reset email passed to test transport for recipient: %s", to_email)
            return True
        except Exception:
            logger.exception("Test email transport failed for recipient: %s", to_email)
            return False

    # 2. Check if SMTP is configured
    if not settings.smtp_host:
        logger.warning(
            "SMTP_HOST is not configured. Email delivery to '%s' suppressed in local/development environment.",
            to_email,
        )
        return False

    # 3. Live SMTP dispatch
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.attach(MIMEText(text_content, "plain", "utf-8"))
    msg.attach(MIMEText(html_content, "html", "utf-8"))

    try:
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10)
        try:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_username and settings.smtp_password:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(msg)
            logger.info("Password reset email successfully dispatched via SMTP to: %s", to_email)
            return True
        finally:
            server.quit()
    except Exception:
        logger.exception("Failed to dispatch password reset email via SMTP to: %s", to_email)
        return False
